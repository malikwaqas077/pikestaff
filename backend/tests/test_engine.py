"""Pricing engine and rules: one test (at least) per PRC, RUL and CFG requirement."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pytest

from app.engine import price
from app.engine.models import FabricLine, Override, QuoteSpec
from app.engine.pricing import working_days_between

from .conftest import AS_OF


def p(spec, rules, rates, **kw):
    return price(spec, rules, rates, AS_OF, kw.get("overrides"))


def fired(result):
    return {f.rule_id: f for f in result.rules_applied}


def with_(spec: QuoteSpec, **kw) -> QuoteSpec:
    data = spec.model_dump()
    data.update(kw)
    return QuoteSpec.model_validate(data)


def fabric(n: int, gsm: int = 380, supply: str = "pike", name: str = "Test Weave") -> FabricLine:
    return FabricLine(name=name, weight_gsm=gsm, roll_width_cm=140, supply=supply,
                      price_per_metre=None if supply == "customer" else Decimal("12.00"),
                      colourways=[f"C{i}" for i in range(n)])


# ------------------------------------------------------------------ PRC


def test_PRC_01_engine_is_pure_and_deterministic(spec, rules, rates):
    a = p(spec, rules, rates)
    b = p(spec, rules, rates)
    assert a.model_dump() == b.model_dump()
    assert a.ok and a.totals is not None


def test_PRC_02_material_lines_for_each_material(spec, rules, rates):
    r = p(spec, rules, rates)
    ids = {ln.id for ln in r.lines if ln.category == "materials"}
    assert {"fabric_1", "fabric_2", "fabric_3", "page_card", "cover", "binding", "labels", "adhesive", "graphics_material"} <= ids
    for ln in r.lines:
        if ln.category == "materials":
            assert ln.quantity > 0 and ln.unit and ln.sources


def test_PRC_02_customer_supplied_fabric_has_handling_not_material_cost(spec, rules, rates):
    s = with_(spec, fabrics=[fabric(10, supply="customer").model_dump()])
    r = p(s, rules, rates)
    line = next(ln for ln in r.lines if ln.id == "fabric_1")
    assert line.unit == "swatch"
    assert line.total == Decimal("0.04") * 10 * 50  # handling per swatch, no fabric cost
    assert any(src.id == "customer_fabric_handling" for src in line.sources)


def test_PRC_03_labour_and_machine_per_stage(spec, rules, rates):
    r = p(spec, rules, rates)
    labour = {ln.id for ln in r.lines if ln.category == "labour"}
    machine = {ln.id for ln in r.lines if ln.category == "machine"}
    assert {"labour_cutting", "labour_edging_pinked", "labour_mounting", "labour_assembly", "labour_quality_check"} <= labour
    assert {"machine_cutting", "machine_edging_pinked", "machine_cover_graphics"} <= machine
    cut = next(ln for ln in r.lines if ln.id == "machine_cutting")
    assert "96.000 machine min" in cut.description  # 1200 swatches x 0.08 min


def test_PRC_04_setup_once_plus_per_book_share(spec, rules, rates):
    r = p(spec, rules, rates)
    setup = [ln for ln in r.lines if ln.category == "setup"]
    assert any(ln.id == "setup_graphics" for ln in setup)
    assert r.totals.setup == sum(ln.total for ln in setup)
    assert r.totals.setup_per_book == (r.totals.setup / spec.books).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # setup does not grow with the run length
    r2 = p(with_(spec, books=200), rules, rates)
    assert r2.totals.setup == r.totals.setup


def test_PRC_05_complexity_factor_from_rules_applied_to_labour(spec, rules, rates):
    s = with_(spec, edge_finish="bound_edge")
    r = p(s, rules, rates)
    assert r.complexity_factor == Decimal("1.15")  # mixed weights 0.05 + bound edge 0.10
    assert {"R-009c", "R-009d"} <= set(fired(r))
    ln = next(ln for ln in r.lines if ln.id == "labour_cutting")
    assert any(src.id == "R-009d" for src in ln.sources)


def test_PRC_05_complexity_is_capped(rules, rates, spec):
    many = [fabric(25, 200, name=f"F{i}").model_dump() for i in range(3)] + [fabric(1, 900, name="Heavy").model_dump()]
    s = with_(spec, edge_finish="bound_edge", swatch_size="100x100", fabrics=many)
    r = p(s, rules, rates)
    raw = Decimal(1) + Decimal("0.20") + Decimal("0.05") + Decimal("0.10") + Decimal("0.05")
    assert r.complexity_factor == min(raw, rates.value("complexity_cap"))


@pytest.mark.parametrize("books,factor,rule", [(10, Decimal(1), None), (50, Decimal("0.92"), "R-010a"),
                                                (250, Decimal("0.85"), "R-010b"), (800, Decimal("0.80"), "R-010c")])
def test_PRC_06_volume_breaks(spec, rules, rates, books, factor, rule):
    s = with_(spec, books=books, date_required=AS_OF + timedelta(days=120))
    r = p(s, rules, rates)
    assert r.labour_multiplier == factor
    if rule:
        assert rule in fired(r)


def test_PRC_07_rush_surcharge_with_lead_time_comparison(spec, rules, rates):
    s = with_(spec, date_required=date(2026, 12, 14))  # 9 working days, needs 13
    r = p(s, rules, rates)
    assert r.ok
    assert r.lead_time.shortfall_days == 4
    rush = next(ln for ln in r.lines if ln.id.startswith("rush_"))
    labour = r.totals.labour
    assert rush.total == (labour * Decimal(30) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    assert "13 working days" in rush.description and "9 available" in rush.description
    assert fired(r)["R-005c"].severity == "warning"


def test_PRC_07_low_rush_band(spec, rules, rates):
    s = with_(spec, date_required=date(2026, 12, 16))  # 11 available, short by 2
    r = p(s, rules, rates)
    assert "R-005b" in fired(r)
    assert any(ln.id == "rush_R-005b" for ln in r.lines)


def test_PRC_08_margin_with_floor(spec, rules, rates):
    r = p(spec, rules, rates)
    assert r.totals.margin == (r.totals.base_cost * Decimal(35) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    assert not r.margin_below_floor
    ov = Override(target="margin_pct", new_value=Decimal(15), reason_category="competitor_price", reason="Matching a competitor quote")
    r2 = p(spec, rules, rates, overrides=[ov])
    assert r2.margin_below_floor
    m = next(ln for ln in r2.lines if ln.id == "margin")
    assert m.overridden and m.original_total == r.totals.margin


def test_PRC_09_shipping_by_band_and_weight(spec, rules, rates):
    r = p(spec, rules, rates)
    ship = next(ln for ln in r.lines if ln.id == "shipping")
    assert r.derived["total_weight_kg"] == Decimal("31.90")
    assert ship.quantity == 3 and ship.total == Decimal("25.50")  # 3 parcels of 15 kg
    r2 = p(with_(spec, shipping="collection"), rules, rates)
    assert r2.totals.shipping == 0


def test_PRC_10_vat_uk_and_export(spec, rules, rates):
    r = p(spec, rules, rates)
    assert r.totals.vat_pct == 20
    assert r.totals.total_inc_vat == r.totals.subtotal_ex_vat + r.totals.vat
    r2 = p(with_(spec, shipping="eu_courier"), rules, rates)
    assert r2.totals.vat == 0 and r2.totals.total_inc_vat == r2.totals.subtotal_ex_vat


def test_PRC_11_money_is_decimal_and_totals_are_sums_of_lines(spec, rules, rates):
    r = p(spec, rules, rates)
    for ln in r.lines:
        assert isinstance(ln.total, Decimal)
        assert ln.total == ln.total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    assert r.totals.subtotal_ex_vat == sum(ln.total for ln in r.lines)
    for cat in ("materials", "labour", "machine", "setup"):
        assert getattr(r.totals, cat) == sum(ln.total for ln in r.lines if ln.category == cat)


# ------------------------------------------------------------------ RUL


def test_RUL_01_splits_into_volumes(spec, rules, rates):
    s = with_(spec, fabrics=[fabric(30, name="A").model_dump(), fabric(20, name="B").model_dump()])
    r = p(s, rules, rates)
    f = fired(r)["R-001"]
    assert r.derived["volumes"] == 2
    assert f.message == "Max 40 distinct swatches per book, so this set needs 2 volumes"
    assert f.version == 1 and f.severity == "warning"
    assert max(r.derived["swatches_per_volume"]) <= 40
    cover = next(ln for ln in r.lines if ln.id == "cover")
    assert cover.quantity == 2 * s.books  # extra cover per extra volume


def test_RUL_02_max_pages_by_binding(spec, rules, rates):
    # 75 mm swatches fit 6 per A4 page; wire-O takes 25 pages, so 39 swatches fit; 39 colourways at 1 per page do not
    s = with_(spec, binding="wire_o", swatch_size="150x150", fabrics=[fabric(36).model_dump()])
    r = p(s, rules, rates)
    assert r.derived["volumes"] == 2 and "R-002c" in fired(r)
    assert r.derived["pages_per_volume_max"] <= 25


def test_RUL_02_block_when_binding_cannot_split(spec, rules, rates):
    s = with_(spec, binding="stitched", swatch_size="150x150", fabrics=[fabric(30).model_dump()])
    r = p(s, rules, rates)
    assert not r.ok
    assert fired(r)["R-002e"].severity == "block"


def test_RUL_03_swatch_must_fit_page(spec, rules, rates):
    r = p(with_(spec, swatch_size="200x300", book_size="a5"), rules, rates)
    assert not r.ok and fired(r)["R-003"].severity == "block"
    assert "does not fit" in fired(r)["R-003"].message
    r2 = p(with_(spec, swatches_per_page=5), rules, rates)  # only 2 fit
    assert not r2.ok and "R-003b" in fired(r2)


def test_RUL_04_moq_warning_and_small_run_charge(spec, rules, rates):
    r = p(with_(spec, books=10), rules, rates)
    assert r.ok
    assert fired(r)["R-004"].severity == "warning"
    line = next(ln for ln in r.lines if ln.id == "rule_R-004")
    assert line.total == Decimal("75.00")


def test_RUL_05_past_date_blocks_and_tight_date_warns(spec, rules, rates):
    r = p(with_(spec, date_required=AS_OF - timedelta(days=1)), rules, rates)
    assert not r.ok and fired(r)["R-005a"].severity == "block"
    r2 = p(with_(spec, date_required=AS_OF + timedelta(days=2)), rules, rates)
    assert not r2.ok and "R-005a" in fired(r2)


def test_RUL_06_eco_build_restricts_and_changes_labour(spec, rules, rates):
    r = p(with_(spec, eco_build=True, cover="pvc_coated"), rules, rates)
    assert not r.ok and fired(r)["R-006a"].severity == "block"
    assert "pvc_coated" in r.disallowed["cover"]
    ok = p(with_(spec, eco_build=True, cover="sustainable_bookcloth"), rules, rates)
    std = p(with_(spec, cover="sustainable_bookcloth"), rules, rates)
    assert ok.ok
    ids = {ln.id for ln in ok.lines}
    assert "adhesive" not in ids and "labour_mounting_eco" in ids and "labour_mounting" not in ids
    assert ok.totals.labour > std.totals.labour  # glue-free mounting takes longer


def test_CFG_04_invalid_combination_names_rule_and_fix(spec, rules, rates):
    r = p(with_(spec, eco_build=True, binding="ring"), rules, rates)
    f = fired(r)["R-006b"]
    assert f.severity == "block" and "screw post or stitched" in f.message


def test_RUL_07_heavy_fabric_board_upgrade(spec, rules, rates):
    s = with_(spec, fabrics=[fabric(12, gsm=700).model_dump()])
    r = p(s, rules, rates)
    line = next(ln for ln in r.lines if ln.id == "rule_R-007")
    assert line.quantity == r.derived["total_pages"]
    assert "700 gsm" in line.description


def test_RUL_08_rules_applied_grouped_by_severity(spec, rules, rates):
    r = p(with_(spec, books=10, date_required=date(2026, 12, 14)), rules, rates)
    sev = [f.severity for f in r.rules_applied]
    assert sev == sorted(sev, key=lambda x: {"block": 0, "warning": 1, "info": 2}[x])
    for f in r.rules_applied:
        assert f.rule_id.startswith("R-") and f.version >= 1 and f.message


def test_bound_edge_needs_100mm_swatch(spec, rules, rates):
    r = p(with_(spec, edge_finish="bound_edge", swatch_size="75x75"), rules, rates)
    assert not r.ok and "R-008" in fired(r)


def test_unknown_option_is_blocked(spec, rules, rates):
    r = p(with_(spec, cover="gold_leaf"), rules, rates)
    assert not r.ok and r.rules_applied[0].rule_id == "SPEC"


def test_pike_fabric_needs_price(spec, rules, rates):
    f = fabric(4).model_dump()
    f["price_per_metre"] = None
    r = p(with_(spec, fabrics=[f]), rules, rates)
    assert not r.ok and "price per metre" in r.rules_applied[0].message


# ------------------------------------------------------------------ CFG


def test_CFG_05_derived_quantities(spec, rules, rates):
    r = p(spec, rules, rates)
    d = r.derived
    assert d["distinct_swatches"] == 24
    assert d["max_swatches_per_page"] == 2
    assert d["pages_per_book"] == 12
    assert d["volumes"] == 1
    assert d["total_swatches"] == 1200
    assert set(d["fabric_metres"]) == {"Alder Velvet", "Wren Boucle", "Marsh Weave"}


def test_CFG_05_pricing_is_fast_enough_for_live_updates(spec, rules, rates):
    import time

    t = time.perf_counter()
    for _ in range(50):
        p(spec, rules, rates)
    per_call_ms = (time.perf_counter() - t) / 50 * 1000
    assert per_call_ms < 50  # the requirement is 300 ms round trip; the engine itself takes a few ms


def test_CFG_06_example_is_valid_and_prices(spec, rules, rates):
    r = p(spec, rules, rates)
    assert r.ok and not r.blocked
    assert r.totals.subtotal_ex_vat == Decimal("1330.55")


def test_custom_book_size(spec, rules, rates):
    r = p(with_(spec, book_size="custom", custom_width_mm=250, custom_height_mm=320), rules, rates)
    assert r.ok and r.derived["size_multiplier"] > 1
    r2 = p(with_(spec, book_size="custom"), rules, rates)
    assert not r2.ok


def test_working_days():
    assert working_days_between(date(2026, 12, 4), date(2026, 12, 7)) == 1  # Fri -> Mon
    assert working_days_between(date(2026, 12, 1), date(2026, 12, 1)) == 0
    assert working_days_between(date(2026, 12, 2), date(2026, 12, 1)) == -1


def test_OVR_01_line_and_total_overrides_marked(spec, rules, rates):
    base = p(spec, rules, rates)
    ovs = [
        Override(target="cover", new_value=Decimal("120.00"), reason_category="material_price_change", reason="Bookcloth supplier discount"),
        Override(target="total", new_value=Decimal("1300.00"), reason_category="customer_relationship", reason="Round figure agreed"),
    ]
    r = p(spec, rules, rates, overrides=ovs)
    cover = next(ln for ln in r.lines if ln.id == "cover")
    assert cover.overridden and cover.original_total == Decimal("140.00") and cover.total == Decimal("120.00")
    assert r.totals.subtotal_ex_vat == Decimal("1300.00")
    po = next(ln for ln in r.lines if ln.id == "price_override")
    assert po.overridden and po.original_total < base.totals.subtotal_ex_vat  # cover override lowered it first


def test_OVR_02_override_needs_reason():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Override(target="total", new_value=Decimal(1), reason_category="other", reason="")
    with pytest.raises(ValidationError):
        Override(target="total", new_value=Decimal(1), reason_category="because", reason="valid text")  # type: ignore[arg-type]
