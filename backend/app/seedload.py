"""Load the seed rule set and rate set from YAML (and export them back)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .engine.models import FabricLine, QuoteSpec, RateSet, RuleSet

SEED_DIR = Path(__file__).resolve().parent / "seed"


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must hold a mapping")
    return data


@lru_cache(maxsize=1)
def seed_rules() -> RuleSet:
    return RuleSet.model_validate(load_yaml(SEED_DIR / "seed_rules.yaml"))


@lru_cache(maxsize=1)
def seed_rates() -> RateSet:
    return RateSet.model_validate(load_yaml(SEED_DIR / "seed_rates.yaml"))


def to_yaml(model: RuleSet | RateSet) -> str:
    data = model.model_dump(mode="json", exclude_none=True)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def example_spec(today: date | None = None) -> QuoteSpec:
    """The brief's scenario: swatch books for a three-piece suite's upholstery range."""
    today = today or date.today()
    return QuoteSpec(
        customer_name="Harbour & Hale Furniture (synthetic)",
        customer_reference="HH-3PS-AW27",
        delivery_postcode="NR1 3QB",
        date_required=today + timedelta(days=21),
        books=50,
        book_type="swatch_book",
        book_size="a4",
        swatch_size="100x100",
        edge_finish="pinked",
        cover="bookcloth_wrapped",
        binding="screw_post",
        eco_build=False,
        cover_graphics="foil_block",
        swatch_labels=True,
        mock_up=False,
        shipping="uk_courier",
        fabrics=[
            FabricLine(
                name="Alder Velvet", usage="main", composition="88% polyester, 12% linen", weight_gsm=420,
                roll_width_cm=140, supply="pike", price_per_metre=Decimal("14.20"),
                colourways=["Ink", "Moss", "Rust", "Oat", "Slate", "Clay", "Fern", "Dove"],
            ),
            FabricLine(
                name="Wren Boucle", usage="contrast", composition="70% wool, 30% polyamide", weight_gsm=540,
                roll_width_cm=137, supply="pike", price_per_metre=Decimal("21.50"),
                colourways=["Chalk", "Pebble", "Charcoal", "Sand", "Ochre", "Sage"],
            ),
            FabricLine(
                name="Marsh Weave", usage="cushion", composition="100% cotton", weight_gsm=260,
                roll_width_cm=150, supply="pike", price_per_metre=Decimal("9.80"),
                colourways=["Natural", "Indigo", "Terracotta", "Olive", "Blush", "Mustard", "Teal", "Stone", "Plum", "Mist"],
            ),
        ],
        notes="Upholstery range for a sofa and two armchairs. Main, contrast and cushion fabrics.",
    )
