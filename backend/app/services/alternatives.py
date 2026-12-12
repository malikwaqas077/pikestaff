"""Search the live catalogue, with all validation and prices from the engine."""

from datetime import date, timedelta
from itertools import product
from typing import Any

from ..engine.models import QuoteSpec, RateSet, RuleSet
from ..engine.pricing import price, working_days_between


def search(spec: QuoteSpec, rules: RuleSet, rates: RateSet, today: date, cheapest: bool = False) -> list[dict[str, Any]]:
    options: dict[str, list[Any]] = {
        k: [o.key for o in rules.options[k] if o.key != "custom" or spec.book_size == "custom"]
        for k in ("book_size", "swatch_size", "cover", "binding", "edge_finish")
    }
    # Page density and the binding determine the volume split in the engine.
    if spec.swatches_per_page is not None:
        options["swatches_per_page"] = [spec.swatches_per_page, None]
    days = int(rates.rate("min_working_days").value)
    if working_days_between(today, spec.date_required) < days:
        earliest = today
        while working_days_between(today, earliest) < days:
            earliest += timedelta(days=1)
        options["date_required"] = [earliest, earliest + timedelta(days=7), earliest + timedelta(days=14)] if not cheapest else [earliest]
    # When no rule or stage reads the cover, changing it affects only its
    # material line. Try covers in cost order and stop at the first valid one.
    independent = cheapest and all(
        '"spec.cover"' not in x.model_dump_json() and '"option.cover.' not in x.model_dump_json() for x in [*rules.rules, *rates.stages]
    )
    if independent:
        costs = {o.key: rates.rate(o.attrs["rate"]).value if o.attrs.get("rate") else 0 for o in rules.options["cover"]}
        options["cover"].sort(key=costs.__getitem__)
        options["cover"] = options.pop("cover")
    candidates = []
    for values in product(*options.values()):
        changes = {k: v for k, v in zip(options, values, strict=True) if getattr(spec, k) != v}
        if cheapest or changes:
            candidates.append(changes)
    if not cheapest:
        candidates.sort(key=len)
    found: list[dict[str, Any]] = []
    seen = set()
    for changes in candidates:
        if not cheapest and len(found) >= 3 and len(changes) > len(found[-1]["changes"]):
            break
        key = tuple((k, v) for k, v in changes.items() if k != "cover")
        if independent and key in seen:
            continue
        result = price(spec.model_copy(update=changes), rules, rates, today)
        if result.ok and result.totals:
            seen.add(key)
            found.append({"changes": changes, "price": result.totals.subtotal_ex_vat, "volumes": result.derived["volumes"]})
    found.sort(key=lambda x: (0 if cheapest else len(x["changes"]), x["price"]))
    return found[: 1 if cheapest else 3]
