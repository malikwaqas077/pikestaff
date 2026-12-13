"""Validation of rule sets and rate sets before they can be saved (ADM-03).

Rule changes are data, so they can be wrong in ways code review would normally
catch. These checks run on every save and every import:

* schema: types, ranges, required fields (Pydantic)
* only whitelisted JSON Logic operators
* every variable a rule reads must exist (spec field, option attribute, derived
  quantity, rate key or flag)
* effect parameters fit the action (a disallow names real options, an add_line
  names a real rate, ...)
* no contradictions: two rules that would set different values for the same
  thing in the same situation are found by probing sample specs
* rates sit inside their allowed range; margin floor is not above the default
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from . import jsonlogic
from .models import LIMIT_NAMES, LINE_CATEGORIES, QuoteSpec, RateSet, RuleSet

SPEC_FIELDS = set(QuoteSpec.model_fields) - {"fabrics"}
DERIVED_VARS = {
    "main_material",
    "distinct_swatches", "fabric_lines", "page_w_mm", "page_h_mm", "swatch_w_mm", "swatch_h_mm",
    "max_swatches_per_page", "swatches_per_page", "max_gsm", "min_gsm", "gsm_ratio",
    "working_days_available", "calendar_days_available", "customer_supplied_lines",
    "volumes", "max_swatches_in_a_volume", "pages_per_book", "pages_per_volume_max", "total_swatches",
    "total_pages", "total_volumes", "size_multiplier", "weight_per_book_kg", "total_weight_kg",
    "production_days", "lead_time_days", "shortfall_days",
}
FLAG_VARS = {"adhesive", "eco_mounting"}


class RuleSetInvalid(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _pydantic_errors(exc: ValidationError) -> list[str]:
    out = []
    for e in exc.errors():
        loc = ".".join(str(p) for p in e["loc"])
        out.append(f"{loc}: {e['msg']}")
    return out


def parse_rule_set(data: dict[str, Any]) -> RuleSet:
    try:
        return RuleSet.model_validate(data)
    except ValidationError as exc:
        raise RuleSetInvalid(_pydantic_errors(exc)) from exc


def parse_rate_set(data: dict[str, Any]) -> RateSet:
    try:
        return RateSet.model_validate(data)
    except ValidationError as exc:
        raise RuleSetInvalid(_pydantic_errors(exc)) from exc


def _check_vars(where: str, logic: Any, rules: RuleSet, rate_keys: set[str]) -> list[str]:
    errors: list[str] = []
    for op in jsonlogic.referenced_ops(logic):
        if op not in jsonlogic.OPERATORS:
            errors.append(f"{where}: unknown operator '{op}'")
    for var in jsonlogic.referenced_vars(logic):
        scope, _, rest = var.partition(".")
        ok = False
        if scope == "spec":
            ok = rest in SPEC_FIELDS
        elif scope == "derived":
            ok = rest in DERIVED_VARS
        elif scope == "rates":
            ok = rest in rate_keys
        elif scope == "flags":
            ok = rest in FLAG_VARS
        elif scope == "limits":
            ok = rest in LIMIT_NAMES
        elif scope == "option":
            field, _, attr = rest.partition(".")
            ok = field in rules.options and bool(attr)
        if not ok:
            errors.append(f"{where}: unknown variable '{var}'")
    return errors


def validate_rules(rules: RuleSet, rates: RateSet) -> list[str]:
    errors: list[str] = []
    rate_keys = {r.key for r in rates.rates}

    seen: set[str] = set()
    for rule in rules.rules:
        where = f"rule {rule.id}"
        if rule.id in seen:
            errors.append(f"{where}: duplicate rule id")
        seen.add(rule.id)
        errors += _check_vars(where + " condition", rule.condition, rules, rate_keys)
        eff = rule.effect
        a = eff.action
        if a == "disallow":
            if not eff.field or eff.field not in rules.options:
                errors.append(f"{where}: disallow needs a field that has options")
            elif not eff.values:
                errors.append(f"{where}: disallow needs at least one value")
            else:
                keys = {o.key for o in rules.options[eff.field]}
                for v in eff.values:
                    if v not in keys:
                        errors.append(f"{where}: '{v}' is not a {eff.field} option")
        elif a == "set_limit":
            if eff.limit not in LIMIT_NAMES:
                errors.append(f"{where}: limit must be one of {', '.join(LIMIT_NAMES)}")
            if eff.value is None:
                errors.append(f"{where}: set_limit needs a value")
            else:
                errors += _check_vars(where + " value", eff.value, rules, rate_keys)
                if isinstance(eff.value, (int, float, str)) and not isinstance(eff.value, bool):
                    try:
                        if Decimal(str(eff.value)) < 1:
                            errors.append(f"{where}: a limit must be at least 1")
                    except Exception:
                        errors.append(f"{where}: limit value must be a number")
        elif a == "set_flags":
            if not eff.flags:
                errors.append(f"{where}: set_flags needs flags")
            else:
                for k in eff.flags:
                    if k not in FLAG_VARS:
                        errors.append(f"{where}: unknown flag '{k}'")
        elif a in ("add_complexity", "labour_multiplier", "rush_surcharge"):
            if eff.amount is None:
                errors.append(f"{where}: {a} needs an amount")
            else:
                errors += _check_vars(where + " amount", eff.amount, rules, rate_keys)
                if isinstance(eff.amount, (int, float, str)) and not isinstance(eff.amount, bool):
                    amt = Decimal(str(eff.amount))
                    if a == "add_complexity" and not (Decimal(0) <= amt <= Decimal(1)):
                        errors.append(f"{where}: complexity amount must be between 0 and 1")
                    if a == "labour_multiplier" and not (Decimal("0.1") <= amt <= Decimal(2)):
                        errors.append(f"{where}: labour multiplier must be between 0.1 and 2")
                    if a == "rush_surcharge" and not (Decimal(0) <= amt <= Decimal(200)):
                        errors.append(f"{where}: rush surcharge must be between 0 and 200%")
        elif a == "add_line":
            if eff.category not in LINE_CATEGORIES:
                errors.append(f"{where}: add_line category must be one of {', '.join(LINE_CATEGORIES)}")
            if not eff.rate or eff.rate not in rate_keys:
                errors.append(f"{where}: add_line needs a rate that exists in the rate set")
            if eff.quantity is not None:
                errors += _check_vars(where + " quantity", eff.quantity, rules, rate_keys)

    for field, opts in rules.options.items():
        opt_keys = [o.key for o in opts]
        if len(opt_keys) != len(set(opt_keys)):
            errors.append(f"options.{field}: duplicate option key")
        if not opt_keys:
            errors.append(f"options.{field}: needs at least one option")
        for o in opts:
            for attr in ("rate", "page_rate", "setup_rate", "per_book_rate"):
                ref = o.attrs.get(attr)
                if ref is not None and ref not in rate_keys:
                    errors.append(f"options.{field}.{o.key}: rate '{ref}' does not exist")

    if not errors:
        errors += _contradictions(rules, rates)
    return errors


def validate_rates(rates: RateSet) -> list[str]:
    errors: list[str] = []
    keys = [r.key for r in rates.rates]
    for k in {k for k in keys if keys.count(k) > 1}:
        errors.append(f"rate {k}: duplicate key")
    for r in rates.rates:
        if r.min is not None and r.value < r.min:
            errors.append(f"rate {r.key}: {r.value} is below the minimum {r.min}")
        if r.max is not None and r.value > r.max:
            errors.append(f"rate {r.key}: {r.value} is above the maximum {r.max}")
    try:
        if rates.value("margin_floor") > rates.value("margin_default"):
            errors.append("margin_floor cannot be above margin_default")
        if rates.value("complexity_cap") < 1:
            errors.append("complexity_cap must be at least 1")
    except KeyError as exc:
        errors.append(str(exc))
    machine_keys = {r.key for r in rates.rates if r.category == "machine"}
    stage_keys = [s.key for s in rates.stages]
    for k in {k for k in stage_keys if stage_keys.count(k) > 1}:
        errors.append(f"stage {k}: duplicate key")
    for s in rates.stages:
        if s.machine and s.machine not in machine_keys:
            errors.append(f"stage {s.key}: machine '{s.machine}' is not a machine rate")
        if s.machine_min > 0 and not s.machine:
            errors.append(f"stage {s.key}: has machine minutes but no machine")
    return errors


# ------------------------------------------------------------- contradictions


def _probe_contexts(rules: RuleSet) -> list[dict[str, Any]]:
    """A grid of plausible contexts used to find rules that clash."""
    out = []
    for books in (1, 10, 24, 25, 49, 50, 120, 199, 200, 350, 499, 500, 2000, 10000):
        for shortfall in (-5, 0, 1, 3, 4, 10):
            for binding in [o.key for o in rules.options.get("binding", [])] or ["screw_post"]:
                out.append({"books": books, "shortfall": shortfall, "binding": binding})
    return out


def _contradictions(rules: RuleSet, rates: RateSet) -> list[str]:
    """Rules that give two different answers to the same question in the same situation."""
    errors: list[str] = []
    rate_values = {r.key: r.value for r in rates.rates}
    groups: dict[str, list[Any]] = {}
    for rule in rules.rules:
        if not rule.enabled:
            continue
        a = rule.effect.action
        if a == "labour_multiplier":
            groups.setdefault("labour_multiplier", []).append(rule)
        elif a == "rush_surcharge":
            groups.setdefault("rush_surcharge", []).append(rule)
        elif a == "set_limit" and rule.effect.limit:
            groups.setdefault("limit:" + rule.effect.limit, []).append(rule)
    reported: set[tuple[str, str]] = set()
    for p in _probe_contexts(rules):
        ctx = {
            "spec": {"books": p["books"], "binding": p["binding"], "eco_build": False, "edge_finish": "pinked"},
            "derived": {"shortfall_days": p["shortfall"], "distinct_swatches": 24, "volumes": 1},
            "rates": rate_values,
            "option": {},
            "flags": {},
            "limits": {},
        }
        for group, members in groups.items():
            firing = []
            for rule in members:
                try:
                    if jsonlogic.truthy(rule.condition, ctx):
                        firing.append(rule)
                except jsonlogic.JsonLogicError:
                    continue
            if len(firing) < 2:
                continue
            if group.startswith("limit:"):
                # several limits on one quantity are fine only if they agree (the engine takes the lowest)
                vals = set()
                for r in firing:
                    try:
                        vals.add(Decimal(str(jsonlogic.evaluate(r.effect.value, ctx))))
                    except jsonlogic.JsonLogicError:
                        pass
                if len(vals) < 2:
                    continue
            a, b = firing[0].id, firing[1].id
            if (a, b) in reported:
                continue
            reported.add((a, b))
            situation = f"{p['books']} books" if group == "labour_multiplier" else (
                f"shortfall of {p['shortfall']} days" if group == "rush_surcharge" else f"binding {p['binding']}")
            errors.append(f"contradictory rules: {a} and {b} both apply at {situation} ({group.replace('_', ' ')})")
    return errors
