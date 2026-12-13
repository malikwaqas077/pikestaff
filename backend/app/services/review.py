"""Deterministic staff language, worked examples and draft creation."""

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from ..engine.models import Rule, RuleSet
from ..seedload import example_spec
from . import knowledge, quotes


def words(v: Any) -> str:
    if isinstance(v, dict):
        op, args = next(iter(v.items()))
        if op == "var":
            labels = {
                "spec.books": "the number of books",
                "derived.distinct_swatches": "the number of distinct swatches",
                "derived.volumes": "the volume count",
                "derived.working_days_available": "the number of working days available",
                "derived.shortfall_days": "the shortfall in days",
                "spec.edge_finish": "the edge finish",
                "derived.max_gsm": "the heaviest fabric (gsm)",
                "spec.eco_build": "the job requires an eco build",
                "derived.main_material": "the first fabric material",
            }
            return labels.get(str(args), str(args).split(".", 1)[-1].replace(".", " ").replace("_", " "))
        parts = [words(a) for a in (args if isinstance(args, list) else [args])]
        if op == "!":
            return "not " + parts[0]
        label = {"==": "is", "!=": "is not", "<": "is below", ">": "is above", "<=": "is at most", ">=": "is at least", "in": "is one of"}.get(op, str(op))
        return (" " + label + " ").join("(" + p + ")" if op == "or" and " and " in p else p for p in parts)
    if isinstance(v, list):
        return ", ".join(map(words, v))
    return str(v).replace("_", " ")


def sentence(rule: Rule) -> str:
    e = rule.effect
    prefix = "For every job" if rule.condition is True else "If " + words(rule.condition)
    a = e.action
    if a == "add_complexity" and isinstance(e.amount, (float, int)):
        effect = f"allow an extra {e.amount * 100:g}% of base labour time (subject to the cap)"
    elif a == "add_complexity":
        effect = f"add {words(e.amount)} to the labour complexity factor"
    elif a == "labour_multiplier":
        effect = (
            f"reduce the labour rate by {(1 - e.amount) * 100:g}%"
            if isinstance(e.amount, (float, int)) and 0 < e.amount < 1
            else f"multiply the labour rate by {words(e.amount)}"
        )
    elif a == "rush_surcharge":
        effect = f"add {words(e.amount)} percent of labour for rush work"
    elif a == "add_line":
        effect = (
            f"apply the {words(e.rate)} rate to each page"
            if e.quantity == {"var": "derived.total_pages"}
            else f"charge for {words(e.quantity or 1)} {e.unit} at the {words(e.rate)} rate"
        )
    elif a == "set_flags":
        effect = ", ".join(f"turn {words(k)} {'on' if v else 'off'}" for k, v in (e.flags or {}).items())
    elif a == "set_limit":
        effect = f"set {words(e.limit)} to {words(e.value)}"
    elif a == "disallow":
        effect = f"exclude {words(e.values)} for {words(e.field)}"
    elif a == "block":
        effect = "stop the quote"
    else:
        effect = ("warn staff" if a == "warn" else "show a note") + " — " + rule.message
    return prefix + ", " + effect.rstrip(".") + "."


def candidate(s: Session, condition: Any, effect: Any, name: str) -> Rule:
    used = {r.id for r in knowledge.live_rules(s).rules}
    key = next(f"R-{i:03}" for i in range(101, 1000) if f"R-{i:03}" not in used)
    return Rule.model_validate(
        dict(id=key, name=name, type="warning" if effect["action"] == "warn" else "pricing_modifier", condition=condition, effect=effect, message=name)
    )


def example(s: Session, payload: dict[str, Any]) -> dict[str, Any]:
    live = knowledge.live_rules(s)
    draft = knowledge.validate_payload(s, "rules", payload, live.version + 1)
    assert isinstance(draft, RuleSet)
    spec = example_spec()
    prices = [quotes.run_price(spec, rules, knowledge.live_rates(s), date.today()) for rules in (live, draft)]
    return {
        "before": str(prices[0].totals.subtotal_ex_vat) if prices[0].totals else None,
        "after": str(prices[1].totals.subtotal_ex_vat) if prices[1].totals else None,
    }


def payload(s: Session, rule: Rule) -> dict[str, Any]:
    body = knowledge.live_rules(s).model_dump(mode="json", exclude_none=True)
    body["rules"].append(rule.model_dump(mode="json", exclude_none=True))
    return body


def draft(s: Session, user: str, role: str, rule: Rule, note: str) -> dict[str, int]:
    row = knowledge.create_draft(s, "rules", user, role, payload(s, rule), note)
    return {"version": row.version}
