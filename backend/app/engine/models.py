"""Domain models for the pricing engine.

These are plain Pydantic models with no I/O. The engine takes a ``QuoteSpec``,
a ``RuleSet`` and a ``RateSet`` and returns a ``QuoteResult``.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Logic = Any

# --------------------------------------------------------------------------- spec


class FabricLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    usage: str = "main"
    composition: str = ""
    weight_gsm: int = Field(ge=50, le=2000)
    roll_width_cm: int = Field(ge=50, le=400)
    supply: Literal["pike", "customer"] = "pike"
    price_per_metre: Decimal | None = Field(default=None, ge=0, le=1000)
    colourways: list[str] = Field(min_length=1, max_length=200)

    @field_validator("colourways")
    @classmethod
    def _clean_colourways(cls, v: list[str]) -> list[str]:
        cleaned = [c.strip() for c in v if c and c.strip()]
        if not cleaned:
            raise ValueError("at least one colourway is needed")
        return cleaned


class QuoteSpec(BaseModel):
    """What the customer wants: the input to the configure screen."""

    model_config = ConfigDict(extra="forbid")

    customer_name: str = Field(min_length=1, max_length=160)
    customer_reference: str = Field(default="", max_length=120)
    delivery_postcode: str = Field(default="", max_length=20)
    date_required: date
    books: int = Field(ge=1, le=10000)
    book_type: str = "swatch_book"
    book_size: str = "a4"
    custom_width_mm: int | None = Field(default=None, ge=80, le=600)
    custom_height_mm: int | None = Field(default=None, ge=80, le=800)
    swatch_size: str = "100x100"
    swatches_per_page: int | None = Field(default=None, ge=1, le=60)
    edge_finish: str = "pinked"
    cover: str = "bookcloth_wrapped"
    binding: str = "screw_post"
    eco_build: bool = False
    cover_graphics: str = "foil_block"
    swatch_labels: bool = True
    mock_up: bool = False
    fabrics: list[FabricLine] = Field(min_length=1, max_length=20)
    shipping: str = "uk_courier"
    notes: str = Field(default="", max_length=4000)


# ------------------------------------------------------------------ rule / rate sets

RuleType = Literal["constraint", "warning", "derivation", "pricing_modifier"]
Action = Literal[
    "block",
    "warn",
    "info",
    "disallow",
    "set_limit",
    "set_flags",
    "add_complexity",
    "labour_multiplier",
    "add_line",
    "rush_surcharge",
]

LIMIT_NAMES = ("max_swatches_per_volume", "max_pages_per_volume")
LINE_CATEGORIES = ("materials", "labour", "machine", "setup", "adjustments")


class Effect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Action
    # disallow
    field: str | None = None
    values: list[str] | None = None
    # set_limit
    limit: str | None = None
    value: Logic = None
    # set_flags
    flags: dict[str, bool] | None = None
    # add_complexity / labour_multiplier / rush_surcharge
    amount: Logic = None
    # add_line
    category: str | None = None
    description: str | None = None
    quantity: Logic = None
    unit: str | None = None
    rate: str | None = None


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^R-\d{3}[a-z]?$")
    version: int = Field(default=1, ge=1)
    name: str = Field(min_length=1, max_length=120)
    type: RuleType
    condition: Logic = True
    effect: Effect
    message: str = Field(min_length=1, max_length=400)
    enabled: bool = True


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[a-z0-9_x]+$")
    label: str
    attrs: dict[str, Any] = Field(default_factory=dict)


class RuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = 1
    options: dict[str, list[Option]]
    rules: list[Rule]

    def option(self, field: str, key: str) -> Option | None:
        for o in self.options.get(field, []):
            if o.key == key:
                return o
        return None


RateCategory = Literal[
    "material", "labour", "machine", "setup", "adjustment", "constraint", "margin", "tax", "quote", "scheduling", "shipping", "approval"
]


class Rate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[a-z0-9_]+$")
    label: str
    value: Decimal
    unit: str
    category: RateCategory
    version: int = Field(default=1, ge=1)
    min: Decimal | None = None
    max: Decimal | None = None


Driver = Literal["per_swatch", "per_book"]


class Stage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[a-z0-9_]+$")
    label: str
    worker_min: Decimal = Field(ge=0)
    machine_min: Decimal = Field(ge=0)
    machine: str | None = None  # rate key of the machine's hourly rate
    driver: Driver
    extra_worker_min_per_volume: Decimal = Field(default=Decimal(0), ge=0)
    condition: Logic = True
    version: int = Field(default=1, ge=1)


class ShippingBand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    unit_label: str  # parcel / pallet
    cost_per_unit: Decimal = Field(ge=0)
    capacity_kg: Decimal = Field(gt=0)
    vat_applies: bool = True
    version: int = Field(default=1, ge=1)


class RateSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = 1
    rates: list[Rate]
    stages: list[Stage]
    shipping: list[ShippingBand]

    def value(self, key: str) -> Decimal:
        for r in self.rates:
            if r.key == key:
                return r.value
        raise KeyError(f"unknown rate: {key}")

    def rate(self, key: str) -> Rate:
        for r in self.rates:
            if r.key == key:
                return r
        raise KeyError(f"unknown rate: {key}")

    def band(self, key: str) -> ShippingBand | None:
        for b in self.shipping:
            if b.key == key:
                return b
        return None


# -------------------------------------------------------------------- overrides

OverrideReason = Literal[
    "customer_relationship", "competitor_price", "complexity_underestimated", "material_price_change", "other"
]


class Override(BaseModel):
    """A designer's change to one line, the margin %, or the final price."""

    model_config = ConfigDict(extra="forbid")

    target: str  # a line id, "margin_pct" or "total"
    new_value: Decimal
    reason_category: OverrideReason
    reason: str = Field(min_length=3, max_length=500)
    user: str = "designer"


# ---------------------------------------------------------------------- result


class Source(BaseModel):
    kind: Literal["rate", "rule", "stage", "option", "spec", "override", "band"]
    id: str
    version: int | None = None
    detail: str = ""


class QuoteLine(BaseModel):
    id: str
    category: Literal["materials", "labour", "machine", "setup", "adjustments", "margin", "shipping"]
    description: str
    quantity: Decimal
    unit: str
    unit_cost: Decimal
    total: Decimal
    sources: list[Source] = Field(default_factory=list)
    overridden: bool = False
    original_total: Decimal | None = None
    override_reason: str | None = None


Severity = Literal["block", "warning", "info"]


class RuleFiring(BaseModel):
    rule_id: str
    version: int
    name: str
    severity: Severity
    message: str


class LeadTime(BaseModel):
    working_days_available: int
    production_days: int
    lead_time_days: int
    shortfall_days: int
    feasible: bool


class Totals(BaseModel):
    materials: Decimal
    labour: Decimal
    machine: Decimal
    setup: Decimal
    adjustments: Decimal
    base_cost: Decimal
    margin_pct: Decimal
    margin: Decimal
    shipping: Decimal
    subtotal_ex_vat: Decimal
    vat_pct: Decimal
    vat: Decimal
    total_inc_vat: Decimal
    price_per_book: Decimal
    setup_per_book: Decimal


class QuoteResult(BaseModel):
    ok: bool
    rules_version: int
    rates_version: int
    as_of: date
    derived: dict[str, Any]
    rules_applied: list[RuleFiring]
    disallowed: dict[str, list[str]]
    lines: list[QuoteLine]
    totals: Totals | None
    lead_time: LeadTime | None
    complexity_factor: Decimal
    labour_multiplier: Decimal
    validity_date: date | None
    margin_below_floor: bool = False
    overrides_applied: list[Override] = Field(default_factory=list)

    @property
    def blocked(self) -> list[RuleFiring]:
        return [r for r in self.rules_applied if r.severity == "block"]
