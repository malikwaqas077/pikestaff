"""Mine repeat decisions, counting each quote once per feature and reason."""

import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from statistics import mean, median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import AuditEvent, OverrideRecord, Quote
from ..engine.models import Override
from ..seedload import example_spec
from . import knowledge, quotes, review


def seed(s: Session) -> None:
    if s.scalar(select(Quote.id).where(Quote.customer_name == "Sample room study (synthetic)").limit(1)):
        return
    for i in range(18):
        day = date(2026, 8, 3) + timedelta(weeks=i)
        spec = example_spec(day)
        spec.customer_name = "Sample room study (synthetic)"
        spec.customer_reference = f"Study-{i + 1}"
        spec.books = 20 + 5 * i
        spec.fabrics[0].name = "Study Velvet" if i < 9 else "Study Linen"
        if i >= 9:
            spec.date_required = day + timedelta(days=4)
        base = quotes.price_live(s, spec, day)
        if not base.totals:
            continue
        pct = 10 if i < 9 else 20
        reason = "Velvet handling" if i < 9 else "Short lead time"
        user = ["sam.designer", "ali.sampling", "jo.sales"][i % 3]
        total = (base.totals.subtotal_ex_vat * (100 + pct) / 100).quantize(Decimal(".01"))
        ov = Override(target="total", new_value=total, reason_category="complexity_underestimated", reason=reason, user=user)
        q = quotes.save_quote(s, spec, [ov], user, "designer", as_of=day, synthetic=True, created_at=datetime.combine(day, time()))
        q.status = "issued"
        if i % 3 == 0:
            q.flag_reviews = {"check": {"user": user, "status": "checked_ok", "note": reason + f" +{pct}%"}}
    s.flush()


def suggestions(s: Session) -> list[dict[str, Any]]:
    limit = next((float(r.value) for r in knowledge.live_rates(s).rates if r.key == "pattern_min_cases"), 5)
    suppressed = set(
        s.scalars(select(AuditEvent.entity_id).where(AuditEvent.entity == "pattern", AuditEvent.action.in_(["pattern_dismissed", "pattern_drafted"])))
    )
    groups: dict[str, dict[int, Any]] = defaultdict(dict)

    def add(q: Quote, reason: str, pct: float, user: str, source: str) -> None:
        text = reason.lower()
        material = q.spec["fabrics"][0]["name"].lower()
        if "velvet" in text and material.endswith("velvet"):
            key = "velvet"
        elif re.search(r"rush|short lead|urgent", text) and q.result["derived"].get("working_days_available", 99) < 5:
            key = "rush"
        elif "stitch" in text and q.spec["binding"] == "stitched":
            key = "stitch"
        elif "overlock" in text and q.spec["edge_finish"] == "overlocked":
            key = "overlock"
        else:
            return
        prev = groups[key].get(q.id)
        groups[key][q.id] = {
            "id": q.id,
            "number": q.number,
            "pct": pct,
            "user": user,
            "reason": reason,
            "source": "override + flag" if prev and source == "flag" else source,
        }

    for q, o in s.execute(select(Quote, OverrideRecord).join(OverrideRecord).where(Quote.synthetic.is_(True)).order_by(OverrideRecord.id)):
        add(q, o.reason, o.pct_change, o.user, "override")
    for q in s.scalars(select(Quote).where(Quote.synthetic.is_(True))):
        for entry in (q.flag_reviews or {}).values():
            note = entry.get("note", "")
            if m := re.search(r"([+-]?\d+(?:\.\d+)?)\s*%", note):
                add(q, note, float(m[1]), entry["user"], "flag")
    conditions = {
        "velvet": {"==": [{"var": "derived.main_material"}, "Velvet"]},
        "rush": {"<": [{"var": "derived.working_days_available"}, 5]},
        "stitch": {"==": [{"var": "spec.binding"}, "stitched"]},
        "overlock": {"==": [{"var": "spec.edge_finish"}, "overlocked"]},
    }
    out = []
    for key, group in sorted(groups.items()):
        if key in suppressed:
            continue
        center = median(x["pct"] for x in group.values())
        rows = [x for x in group.values() if abs(x["pct"] - center) <= 2.5]
        if len(rows) < limit or len(rows) < 0.8 * len(group) or not 0 < center <= 100:
            continue
        avg = mean(x["pct"] for x in rows)
        rule = review.candidate(s, conditions[key], {"action": "add_complexity", "amount": round(avg / 100, 3)}, key.title() + " handling allowance")
        evidence = f"{len(rows)} jobs by {len({x['user'] for x in rows})} people, average {avg:+.1f}% on total price."
        out.append(dict(key=key, rule=rule.model_dump(exclude_none=True), sentence=review.sentence(rule), evidence=evidence, quotes=rows))
    return out
