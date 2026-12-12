"""Synthetic demo data: about 200 past quotes and designer overrides.

Generated with a fixed random seed so every install has the same history.
EVERYTHING here is invented and labelled "synthetic demo data" in the UI.
The override patterns are planted on purpose so the rule-suggestion miner (AI-03)
has something real to find:

* stitched (glue-free) binding: designers usually raise the price 6 to 11%
* overlocked edges: designers usually raise the price 4 to 8%
* one long-standing customer: designers usually lower the price 4 to 8%
* plus random noise in both directions on other quotes
"""

from __future__ import annotations

import json
import random
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import Quote
from ..engine.models import FabricLine, Override, QuoteSpec
from . import knowledge, quotes

SEED = 20261211
ANCHOR = date(2026, 12, 1)  # history runs for the 12 months before this date
GOLDEN_DIR = Path(__file__).resolve().parent.parent / "seed" / "golden"

CUSTOMERS = [
    "Harbour & Hale Furniture", "Marlow & Finch", "Northgate Interiors", "Kestrel Upholstery", "Brightwater Home",
    "Oakmere Sofas", "Linden & Co", "Saltmarsh Living", "Hollins Contract", "Redfern Fabrics", "Ashby Weaving",
    "Copperfield Interiors", "Wyvern Seating", "Fenland Furnishings", "Calder Mills", "Maison Arden", "Bramble Studio",
    "Thornbury Hotels", "Greyfriars Design", "Elmstead Textiles", "Quayside Home", "Larkspur Fabrics",
]
FABRIC_NAMES = ["Velvet", "Boucle", "Weave", "Chenille", "Linen", "Twill", "Herringbone", "Plush", "Tweed", "Matelasse"]
COLOURS = ["Ink", "Moss", "Rust", "Oat", "Slate", "Clay", "Fern", "Dove", "Chalk", "Pebble", "Charcoal", "Sand", "Ochre", "Sage",
           "Natural", "Indigo", "Terracotta", "Olive", "Blush", "Mustard", "Teal", "Stone", "Plum", "Mist", "Copper", "Navy",
           "Bracken", "Heather", "Saffron", "Juniper", "Flint", "Ember", "Cobalt", "Biscuit", "Willow", "Graphite"]
LOST_REASONS = ["Price higher than competitor", "Lead time too long", "Customer postponed the range", "Went with a cheaper finish elsewhere"]


def _syn(name: str) -> str:
    return f"{name} (synthetic)"


def _random_spec(rng: random.Random, as_of: date) -> QuoteSpec:
    eco = rng.random() < 0.22
    book_type = rng.choices(["swatch_book", "ring_binder", "hanger_card", "waterfall"], [60, 18, 12, 10])[0]
    size = rng.choices(["a5", "a4", "a3"], [20, 65, 15])[0]
    swatch = rng.choices(["75x75", "100x100", "150x150"], [25, 55, 20])[0]
    edge = rng.choices(["straight_cut", "pinked", "overlocked", "bound_edge"], [15, 50, 25, 10])[0]
    if edge == "bound_edge" and swatch == "75x75":
        swatch = "100x100"
    if eco:
        cover = rng.choice(["sustainable_bookcloth", "printed_board"])
        binding = rng.choices(["stitched", "screw_post"], [60, 40])[0]
    else:
        cover = rng.choices(["printed_board", "bookcloth_wrapped", "sustainable_bookcloth", "pvc_coated"], [25, 40, 15, 20])[0]
        binding = rng.choices(["screw_post", "ring", "wire_o", "stitched"], [45, 25, 15, 15])[0]
        if book_type == "ring_binder":
            binding = "ring"
    n_lines = rng.choices([1, 2, 3, 4], [20, 35, 35, 10])[0]
    fabrics = []
    used_colours = rng.sample(COLOURS, k=len(COLOURS))
    ci = 0
    for i in range(n_lines):
        k = rng.randint(3, 14)
        cols = [used_colours[(ci + j) % len(used_colours)] for j in range(k)]
        ci += k
        supply = "customer" if rng.random() < 0.15 else "pike"
        fabrics.append(
            FabricLine(
                name=f"{rng.choice(['Alder', 'Wren', 'Marsh', 'Fen', 'Ouse', 'Nene', 'Holt', 'Brecks', 'Wash', 'Ely'])} {rng.choice(FABRIC_NAMES)}",
                usage=["main", "contrast", "cushion", "other"][min(i, 3)],
                weight_gsm=rng.choice([220, 260, 300, 340, 380, 420, 480, 540, 620, 700]),
                roll_width_cm=rng.choice([137, 140, 145, 150]),
                supply=supply,
                price_per_metre=None if supply == "customer" else Decimal(str(rng.choice([8.5, 9.8, 11.4, 12.9, 14.2, 16.8, 19.5, 21.5, 26.0]))),
                colourways=cols,
            )
        )
    books = rng.choices([10, 20, 25, 30, 40, 50, 60, 75, 100, 120, 150, 200, 250, 300, 400, 500, 750],
                        [4, 6, 8, 8, 9, 12, 8, 8, 9, 5, 5, 5, 3, 3, 2, 2, 1])[0]
    return QuoteSpec(
        customer_name=_syn(rng.choice(CUSTOMERS)),
        customer_reference=f"REF-{rng.randint(1000, 9999)}",
        date_required=as_of + timedelta(days=rng.randint(12, 45)),
        books=books,
        book_type=book_type,
        book_size=size,
        swatch_size=swatch,
        edge_finish=edge,
        cover=cover,
        binding=binding,
        eco_build=eco,
        cover_graphics=rng.choices(["none", "foil_block", "full_colour"], [30, 50, 20])[0],
        swatch_labels=rng.random() < 0.8,
        mock_up=rng.random() < 0.12,
        fabrics=fabrics,
        shipping=rng.choices(["collection", "uk_courier", "uk_pallet", "eu_courier", "rest_of_world"], [10, 55, 15, 15, 5])[0],
        notes="Synthetic demo data",
    )


def _planted_override(rng: random.Random, spec: QuoteSpec) -> tuple[float, str, str] | None:
    """Return (pct change, reason category, reason) or None."""
    if spec.customer_name == _syn("Marlow & Finch") and rng.random() < 0.9:
        return (-rng.uniform(4, 8), "customer_relationship", "Long-standing account, agreed rate")
    if spec.binding == "stitched" and rng.random() < 0.75:
        pct = rng.uniform(6, 11) if rng.random() < 0.85 else -rng.uniform(1, 3)
        return (pct, "complexity_underestimated", "Stitching took longer than the estimate on similar jobs")
    if spec.edge_finish == "overlocked" and rng.random() < 0.45:
        pct = rng.uniform(4, 8) if rng.random() < 0.8 else -rng.uniform(1, 3)
        return (pct, "complexity_underestimated", "Overlocking time underestimated")
    if rng.random() < 0.08:
        pct = rng.uniform(-4, 4)
        cat = rng.choice(["competitor_price", "material_price_change", "other"])
        return (pct, cat, "Adjusted after a call with the customer")
    return None


def generate(s: Session, n: int = 200) -> int:
    rng = random.Random(SEED)  # noqa: S311 - demo data, not security
    made = 0
    attempts = 0
    while made < n and attempts < n * 4:
        attempts += 1
        days_back = rng.randint(1, 365)
        as_of = ANCHOR - timedelta(days=days_back)
        if as_of.weekday() >= 5:
            as_of -= timedelta(days=as_of.weekday() - 4)
        spec = _random_spec(rng, as_of)
        rules, rates = knowledge.live_rules(s), knowledge.live_rates(s)
        base = quotes.run_price(spec, rules, rates, as_of, [])
        if not base.ok or base.totals is None:
            continue
        overrides: list[Override] = []
        planted = _planted_override(rng, spec)
        if planted is not None:
            pct, cat, reason = planted
            new_total = (base.totals.subtotal_ex_vat * Decimal(str(1 + pct / 100))).quantize(Decimal("0.01"))
            overrides = [Override(target="total", new_value=new_total, reason_category=cat, reason=reason,  # type: ignore[arg-type]
                                  user=rng.choice(["sam.designer", "ali.sampling", "jo.sales"]))]
        status = rng.choices(["accepted", "lost", "issued", "draft"], [45, 25, 20, 10])[0]
        created = datetime.combine(as_of, datetime.min.time()) + timedelta(hours=rng.randint(8, 17), minutes=rng.randint(0, 59))
        q = quotes.save_quote(s, spec, overrides, user=overrides[0].user if overrides else "sam.designer", role="designer",
                              as_of=as_of, synthetic=True, created_at=created)
        q.status = status
        if status == "lost":
            q.lost_reason = rng.choice(LOST_REASONS)
        made += 1
    s.flush()
    return made


# ------------------------------------------------------------------- golden


def golden_files() -> list[Path]:
    return sorted(GOLDEN_DIR.glob("*.json"))


def load_golden(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def insert_golden(s: Session) -> int:
    n = 0
    for p in golden_files():
        g = load_golden(p)
        spec = QuoteSpec.model_validate(g["spec"])
        as_of = date.fromisoformat(g["as_of"])
        q = quotes.save_quote(s, spec, [], user="seed", role="admin", as_of=as_of, synthetic=True,
                              created_at=datetime.combine(as_of, datetime.min.time()) + timedelta(hours=9))
        q.golden = True
        q.status = "issued"
        n += 1
    return n


def insert_waiting(s: Session, today: date | None = None) -> int:
    """Two synthetic quotes already sent for approval, so the Approvals page has something to show."""
    from ..seedload import example_spec
    from . import approval

    today = today or date.today()
    base = example_spec(today)
    made = 0
    for cust, ref, kind, value, cat, reason in [
        ("Kestrel Upholstery", "KU-SS27", "total_pct", Decimal("18"), "complexity_underestimated",
         "Customer wants hand-finished bound edges on the hero swatches"),
        ("Oakmere Sofas", "OS-RANGE-12", "margin", Decimal("15"), "customer_relationship",
         "Matching last year's price for a key account"),
    ]:
        spec = base.model_copy(update={"customer_name": _syn(cust), "customer_reference": ref, "books": 80 if kind == "margin" else 50,
                                       "date_required": today + timedelta(days=30), "notes": "Synthetic demo data"})
        if kind == "margin":
            ov = Override(target="margin_pct", new_value=value, reason_category=cat, reason=reason, user="sam.designer")  # type: ignore[arg-type]
        else:
            engine = quotes.price_live(s, spec, today)
            assert engine.totals is not None
            new_total = (engine.totals.subtotal_ex_vat * (1 + value / 100)).quantize(Decimal("0.01"))
            ov = Override(target="total", new_value=new_total, reason_category=cat, reason=reason, user="sam.designer")  # type: ignore[arg-type]
        q = quotes.save_quote(s, spec, [ov], user="sam.designer", role="designer", as_of=today, synthetic=True)
        approval.request(s, q, "sam.designer", "designer", "Synthetic demo: please check before it goes out")
        made += 1
    return made


def bootstrap(s: Session, synthetic_count: int = 200) -> dict[str, int]:
    """Seed an empty database: knowledge v1, golden quotes, synthetic history."""
    knowledge.ensure_seeded(s)
    have = s.scalar(select(func.count()).select_from(Quote)) or 0
    if have:
        return {"golden": 0, "synthetic": 0}
    g = insert_golden(s)
    n = generate(s, synthetic_count)
    w = insert_waiting(s) if synthetic_count else 0
    return {"golden": g, "synthetic": n + w}
