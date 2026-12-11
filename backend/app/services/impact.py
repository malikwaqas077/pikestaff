"""Impact check: re-run saved quotes against a proposed rule or rate change (IMP-01, IMP-02).

Baseline = the live rule set and rate set. Proposed = the same, with the draft
version swapped in. Each quote keeps its own date and overrides, so the only
thing that differs between the two runs is the proposed change.
"""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Quote
from ..engine.models import Override, QuoteSpec
from ..engine.pricing import price
from . import knowledge


def impact_report(s: Session, kind: knowledge.Kind, version: int, limit_movers: int = 10) -> dict[str, Any]:
    t0 = time.perf_counter()
    draft_row = knowledge.get_row(s, kind, version)
    proposed_model = knowledge.to_model(draft_row)
    live_rules, live_rates = knowledge.live_rules(s), knowledge.live_rates(s)
    new_rules = proposed_model if kind == "rules" else live_rules
    new_rates = proposed_model if kind == "rates" else live_rates

    quotes = list(s.scalars(select(Quote).order_by(Quote.id)))
    changed: list[dict[str, Any]] = []
    golden_hits: list[dict[str, Any]] = []
    newly_blocked: list[dict[str, Any]] = []
    unblocked = 0
    shift = Decimal(0)
    base_sum = Decimal(0)
    for q in quotes:
        spec = QuoteSpec.model_validate(q.spec)
        ovs = [Override.model_validate(o) for o in (q.overrides or [])]
        before = price(spec, live_rules, live_rates, q.as_of, ovs)
        after = price(spec, new_rules, new_rates, q.as_of, ovs)
        a = before.totals.subtotal_ex_vat if before.totals else None
        b = after.totals.subtotal_ex_vat if after.totals else None
        if a is not None:
            base_sum += a
        if before.ok and not after.ok:
            item = {"id": q.id, "number": q.number, "customer": q.customer_name, "golden": q.golden,
                    "reasons": [f.message for f in after.blocked]}
            newly_blocked.append(item)
            if q.golden:
                golden_hits.append({**item, "old": str(a), "new": None, "delta": None, "pct": None})
            continue
        if not before.ok and after.ok:
            unblocked += 1
            continue
        if a is None or b is None or a == b:
            continue
        delta = b - a
        shift += delta
        pct = (delta / a * 100).quantize(Decimal("0.1")) if a else Decimal(0)
        fired_before = {(f.rule_id, f.version) for f in before.rules_applied}
        fired_after = {(f.rule_id, f.version) for f in after.rules_applied}
        lines_before = {ln.id: ln.total for ln in before.lines}
        lines_after = {ln.id: ln.total for ln in after.lines}
        moved = sorted(
            ((lid, lines_after.get(lid, Decimal(0)) - lines_before.get(lid, Decimal(0))) for lid in set(lines_before) | set(lines_after)),
            key=lambda x: -abs(x[1]),
        )
        why = [f"{lid} {'+' if d > 0 else ''}{d}" for lid, d in moved if d != 0][:3]
        why += [f"{r} v{v} now fires" for r, v in sorted(fired_after - fired_before)]
        why += [f"{r} v{v} no longer fires" for r, v in sorted(fired_before - fired_after)]
        item = {
            "id": q.id,
            "number": q.number,
            "customer": q.customer_name,
            "status": q.status,
            "golden": q.golden,
            "synthetic": q.synthetic,
            "old": str(a),
            "new": str(b),
            "delta": str(delta),
            "pct": str(pct),
            "why": why,
        }
        changed.append(item)
        if q.golden:
            golden_hits.append(item)

    movers = sorted(changed, key=lambda c: -abs(Decimal(c["delta"])))[:limit_movers]
    duration = time.perf_counter() - t0
    return {
        "kind": kind,
        "version": version,
        "status": draft_row.status,
        "compared_with": {"rules": live_rules.version, "rates": live_rates.version},
        "quotes_checked": len(quotes),
        "quotes_changed": len(changed),
        "quotes_newly_blocked": len(newly_blocked),
        "quotes_unblocked": unblocked,
        "total_value_shift": str(shift),
        "total_value_shift_pct": str((shift / base_sum * 100).quantize(Decimal("0.01"))) if base_sum else "0",
        "increases": sum(1 for c in changed if Decimal(c["delta"]) > 0),
        "decreases": sum(1 for c in changed if Decimal(c["delta"]) < 0),
        "biggest_movers": movers,
        "golden_changed": golden_hits,
        "newly_blocked": newly_blocked[:20],
        "changes": knowledge.diff_payloads(kind, knowledge.live_row(s, kind).payload, draft_row.payload),
        "duration_s": round(duration, 3),
    }
