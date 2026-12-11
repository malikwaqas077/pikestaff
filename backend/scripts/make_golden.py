"""Write the 10 golden reference quotes (spec + versions + expected totals).

Run once when the seed data is agreed; afterwards the golden files are the
reference and tests fail if the engine drifts from them by a penny.
Usage: uv run python scripts/make_golden.py [--force]
"""

from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.engine import price  # noqa: E402
from app.engine.models import FabricLine, QuoteSpec  # noqa: E402
from app.seedload import example_spec, seed_rates, seed_rules  # noqa: E402

AS_OF = date(2026, 12, 1)
OUT = Path(__file__).resolve().parent.parent / "app" / "seed" / "golden"


def fab(name, n, gsm=380, price="12.50", usage="main", supply="pike", width=140):
    return FabricLine(name=name, usage=usage, weight_gsm=gsm, roll_width_cm=width, supply=supply,
                      price_per_metre=None if supply == "customer" else Decimal(price),
                      colourways=[f"{name} {i + 1}" for i in range(n)])


def base(**kw):
    s = example_spec(AS_OF).model_dump()
    s.update(kw)
    return QuoteSpec.model_validate(s)


CASES = {
    "01_three_piece_suite": ("The brief's scenario: 50 A4 books, 24 colourways over main, contrast and cushion fabrics", base()),
    "02_eco_build": ("Eco build: sustainable bookcloth, stitched binding, glue-free mounting",
                     base(eco_build=True, cover="sustainable_bookcloth", binding="stitched", customer_name="Fenland Furnishings (synthetic)",
                          fabrics=[fab("Ely Linen", 10, 300), fab("Ouse Weave", 8, 340, usage="contrast")])),
    "03_rush_job": ("Rush: needed in 9 working days against a 13-day lead time",
                    base(date_required=date(2026, 12, 14), customer_name="Kestrel Upholstery (synthetic)")),
    "04_two_volume_set": ("54 colourways: over the 40-swatch limit, so the set splits into 2 volumes",
                          base(customer_name="Oakmere Sofas (synthetic)", books=80,
                               fabrics=[fab("Holt Velvet", 20, 420), fab("Wash Boucle", 18, 520, usage="contrast"), fab("Fen Twill", 16, 300, usage="cushion")])),
    "05_below_moq": ("10 books: below the minimum order, small-run charge added",
                     base(books=10, customer_name="Bramble Studio (synthetic)", cover_graphics="none")),
    "06_heavy_fabric": ("700 gsm fabric: board upgrade per page",
                        base(customer_name="Hollins Contract (synthetic)", edge_finish="overlocked",
                             fabrics=[fab("Brecks Chenille", 12, 700, "18.90")])),
    "07_bound_edge": ("Bound edges on 150 mm swatches: complexity +0.10",
                      base(customer_name="Thornbury Hotels (synthetic)", swatch_size="150x150", edge_finish="bound_edge", book_size="a3", books=30,
                           fabrics=[fab("Nene Plush", 9, 460, "24.00")])),
    "08_customer_fabric_export": ("Customer-supplied fabric shipped to the EU: handling charge, no VAT",
                                  base(customer_name="Maison Arden (synthetic)", shipping="eu_courier",
                                       fabrics=[fab("Linden Chenille", 12, 520, supply="customer")])),
    "09_large_run_pallet": ("600 books on pallets: 500+ volume break",
                            base(customer_name="Brightwater Home (synthetic)", books=600, shipping="uk_pallet",
                                 date_required=date(2027, 2, 26))),
    "10_a3_ring_binder_mockup": ("A3 ring binder, full-colour cover, mock-up first",
                                 base(customer_name="Greyfriars Design (synthetic)", book_type="ring_binder", book_size="a3", binding="ring",
                                      swatch_size="150x150", cover="printed_board", cover_graphics="full_colour", mock_up=True, books=40,
                                      date_required=date(2027, 1, 29), fabrics=[fab("Wren Herringbone", 14, 360, "15.60")])),
}


def main() -> None:
    force = "--force" in sys.argv
    OUT.mkdir(parents=True, exist_ok=True)
    rules, rates = seed_rules(), seed_rates()
    for key, (desc, spec) in CASES.items():
        path = OUT / f"{key}.json"
        if path.exists() and not force:
            print(f"keep {path.name}")
            continue
        r = price(spec, rules, rates, AS_OF)
        assert r.ok, (key, [f.message for f in r.rules_applied if f.severity == "block"])
        assert r.totals is not None
        data = {
            "key": key,
            "description": desc,
            "as_of": AS_OF.isoformat(),
            "rules_version": rules.version,
            "rates_version": rates.version,
            "spec": spec.model_dump(mode="json"),
            "expected": {
                "subtotal_ex_vat": str(r.totals.subtotal_ex_vat),
                "total_inc_vat": str(r.totals.total_inc_vat),
                "price_per_book": str(r.totals.price_per_book),
                "base_cost": str(r.totals.base_cost),
                "volumes": r.derived["volumes"],
                "lead_time_days": r.lead_time.lead_time_days if r.lead_time else None,
                "rules_fired": sorted(f.rule_id for f in r.rules_applied),
            },
        }
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path.name}: £{r.totals.subtotal_ex_vat} ex VAT, rules {data['expected']['rules_fired']}")


if __name__ == "__main__":
    main()
