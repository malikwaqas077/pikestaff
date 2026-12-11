"""Golden quotes: 10 reference quotes that must price exactly, to the penny.

The first one is also checked against an independent hand calculation written
out below, line by line, from the seed rates (not using any engine function).
"""

from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pytest

from app.engine import price
from app.engine.models import QuoteSpec
from app.services.synthetic import golden_files, load_golden

GOLDEN = golden_files()


def test_there_are_ten_golden_quotes():
    assert len(GOLDEN) == 10


@pytest.mark.parametrize("path", GOLDEN, ids=[p.stem for p in GOLDEN])
def test_golden_quote_prices_exactly(path, rules, rates):
    g = load_golden(path)
    assert g["rules_version"] == rules.version and g["rates_version"] == rates.version
    r = price(QuoteSpec.model_validate(g["spec"]), rules, rates, date.fromisoformat(g["as_of"]))
    e = g["expected"]
    assert r.ok
    assert str(r.totals.subtotal_ex_vat) == e["subtotal_ex_vat"]
    assert str(r.totals.total_inc_vat) == e["total_inc_vat"]
    assert str(r.totals.price_per_book) == e["price_per_book"]
    assert r.derived["volumes"] == e["volumes"]
    assert sorted(f.rule_id for f in r.rules_applied) == e["rules_fired"]


def _m(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def test_golden_three_piece_suite_hand_calculation():
    """The brief's scenario worked by hand: 50 A4 books, 24 colourways, 100 mm pinked swatches."""
    D = Decimal
    books, swatches = 50, 24
    total_swatches = books * swatches  # 1200
    area = D("0.1") * D("0.1")  # m2 per swatch
    wastage = D("1.12")

    def fabric(colourways: int, roll_cm: int, price_m: str) -> Decimal:
        usable_m = D(roll_cm - 4) / 100  # 2 cm selvedge each side
        metres = _q(colourways * books * area / usable_m * wastage)
        return _m(metres * D(price_m))

    materials = (
        fabric(8, 140, "14.20")  # Alder Velvet  3.294 m -> 46.77
        + fabric(6, 137, "21.50")  # Wren Boucle 2.526 m -> 54.31
        + fabric(10, 150, "9.80")  # Marsh Weave 3.836 m -> 37.59
        + _m(D(12 * books) * D("0.30"))  # page card: 2 per page -> 12 pages
        + _m(books * D("2.80"))  # bookcloth cover
        + _m(books * D("0.60"))  # screw post
        + _m(total_swatches * D("0.03"))  # labels
        + _m(total_swatches * D("0.01"))  # adhesive
        + _m(books * D("0.35"))  # foil per cover
    )
    assert materials == D("554.17")

    complexity = D("1.05")  # weights 260 to 540 gsm differ by more than 2x
    rate = D("18.50") * D("0.92")  # 50 books: volume break
    worker_minutes = {
        "cutting": total_swatches * D("0.08"), "pinking": total_swatches * D("0.05"), "mounting": total_swatches * D("0.20"),
        "labelling": total_swatches * D("0.05"), "assembly": books * D("3.0"), "graphics": books * D("0.5"),
        "qc": books * D("1.0"), "packing": books * D("0.8"),
    }
    labour = sum((_m(m * complexity / 60 * rate) for m in worker_minutes.values()), D(0))
    assert labour == D("214.74")

    machine = (_m(total_swatches * D("0.08") / 60 * 22) + _m(total_swatches * D("0.05") / 60 * 15) + _m(books * D("0.5") / 60 * 30))
    assert machine == D("62.70")

    setup = (
        _m(D(30) / 60 * D("18.50"))  # job admin
        + _m(D(20) / 60 * (D("18.50") + 22))  # cutting press setup
        + _m(D(20) / 60 * (D("18.50") + 15))  # pinking setup
        + _m(D(20) / 60 * (D("18.50") + 30))  # foil press setup
        + D("85.00")  # foil die
    )
    assert setup == D("135.09")

    base = materials + labour + machine + setup
    margin = _m(base * D("0.35"))
    weight = (D("0.35") + D("0.012") * swatches) * books  # 31.9 kg
    parcels = math.ceil(weight / 15)
    shipping = parcels * D("8.50")
    total = base + margin + shipping
    assert (base, margin, shipping, total) == (D("966.70"), D("338.35"), D("25.50"), D("1330.55"))
    assert _m(total / books) == D("26.61")

    g = load_golden(GOLDEN[0])
    assert g["expected"]["subtotal_ex_vat"] == str(total)
