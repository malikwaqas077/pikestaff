"""Property-based tests (hypothesis): invariants that hold for any valid spec."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.engine import price
from app.engine.models import FabricLine, QuoteSpec
from app.seedload import seed_rates, seed_rules

RULES, RATES = seed_rules(), seed_rates()
AS_OF = date(2026, 12, 1)
FAR = AS_OF + timedelta(days=400)  # far enough that no rush applies

fabric_st = st.builds(
    FabricLine,
    name=st.sampled_from(["Alder", "Wren", "Marsh", "Fen"]),
    usage=st.sampled_from(["main", "contrast", "cushion", "other"]),
    weight_gsm=st.integers(150, 900),
    roll_width_cm=st.integers(120, 160),
    supply=st.sampled_from(["pike", "pike", "customer"]),
    price_per_metre=st.decimals(Decimal("5"), Decimal("40"), places=2),
    colourways=st.lists(st.sampled_from(["Ink", "Moss", "Rust", "Oat", "Slate", "Clay"]), min_size=1, max_size=18),
)

spec_st = st.builds(
    QuoteSpec,
    customer_name=st.just("Property Test (synthetic)"),
    date_required=st.just(FAR),
    books=st.integers(1, 2000),
    book_type=st.sampled_from(["swatch_book", "ring_binder", "hanger_card", "waterfall"]),
    book_size=st.sampled_from(["a5", "a4", "a3"]),
    swatch_size=st.sampled_from(["75x75", "100x100", "150x150"]),
    edge_finish=st.sampled_from(["straight_cut", "pinked", "overlocked"]),
    cover=st.sampled_from(["printed_board", "bookcloth_wrapped", "sustainable_bookcloth"]),
    binding=st.sampled_from(["screw_post", "ring", "wire_o"]),
    eco_build=st.just(False),
    cover_graphics=st.sampled_from(["none", "foil_block", "full_colour"]),
    swatch_labels=st.booleans(),
    mock_up=st.booleans(),
    fabrics=st.lists(fabric_st, min_size=1, max_size=4),
    shipping=st.sampled_from(["collection", "uk_courier", "uk_pallet", "eu_courier"]),
)

SETTINGS = settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])


def run(spec: QuoteSpec):
    return price(spec, RULES, RATES, AS_OF)


@SETTINGS
@given(spec_st)
def test_property_total_positive(spec):
    r = run(spec)
    if r.ok:
        assert r.totals.subtotal_ex_vat > 0
        assert r.totals.total_inc_vat >= r.totals.subtotal_ex_vat


@SETTINGS
@given(spec_st)
def test_property_total_equals_sum_of_lines(spec):
    r = run(spec)
    if r.ok:
        assert r.totals.subtotal_ex_vat == sum(ln.total for ln in r.lines)
        assert r.totals.base_cost == sum(ln.total for ln in r.lines if ln.category not in ("margin", "shipping"))


@SETTINGS
@given(spec_st)
def test_property_never_more_than_max_swatches_in_a_volume(spec):
    r = run(spec)
    if r.ok:
        assert r.derived["max_swatches_in_a_volume"] <= int(RATES.value("max_swatches_per_book"))
        assert sum(r.derived["swatches_per_volume"]) == r.derived["distinct_swatches"]


@SETTINGS
@given(spec_st, st.integers(1, 500))
def test_property_more_books_never_raises_price_per_book(spec, extra):
    """Excluding shipping (which steps up per parcel), the price per book never rises with the run."""
    a = run(spec)
    b = run(spec.model_copy(update={"books": min(spec.books + extra, 10000)}))
    if a.ok and b.ok:
        per_a = (a.totals.subtotal_ex_vat - a.totals.shipping) / spec.books
        per_b = (b.totals.subtotal_ex_vat - b.totals.shipping) / b.derived["total_volumes"] * b.derived["volumes"]  # = per book
        # one penny per line of tolerance for rounding
        assert per_b <= per_a + Decimal("0.01") * len(b.lines) / spec.books + Decimal("0.01")


@SETTINGS
@given(spec_st)
def test_property_adding_a_colourway_never_lowers_total(spec):
    a = run(spec)
    fabs = [f.model_copy() for f in spec.fabrics]
    fabs[0] = fabs[0].model_copy(update={"colourways": fabs[0].colourways + ["Extra"]})
    b = run(spec.model_copy(update={"fabrics": fabs}))
    if a.ok and b.ok:
        assert b.totals.subtotal_ex_vat >= a.totals.subtotal_ex_vat


@SETTINGS
@given(spec_st)
def test_property_deterministic(spec):
    assert run(spec).model_dump() == run(spec).model_dump()


@SETTINGS
@given(spec_st)
def test_property_margin_is_default_percentage_of_base(spec):
    r = run(spec)
    if r.ok:
        expected = (r.totals.base_cost * RATES.value("margin_default") / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        assert r.totals.margin == expected
        assert not r.margin_below_floor


@SETTINGS
@given(spec_st)
def test_property_blocked_quotes_have_no_price(spec):
    r = run(spec)
    if not r.ok:
        assert r.totals is None and r.lines == [] and r.blocked
