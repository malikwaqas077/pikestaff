"""Manager approval for flagged quotes.

A normal quote issues straight away. A quote needs a second pair of eyes when:

* the Checks tab flags it as unusual against similar past quotes (``insights.unusual_flags``), or
* its margin is below the ``approval_margin_min_pct`` rate, or
* overrides move its price more than ``approval_override_max_pct`` away from the engine's price.

Both thresholds are ordinary rates, so changing them goes through the same draft,
impact check and approval as any other rate. Nothing here prices anything: the
engine's result is read, never changed.

An approval is tied to a fingerprint of the exact spec, overrides and total that
were approved. Editing the quote afterwards voids it, so what goes to the customer
is what the approver saw.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Quote, utcnow
from ..engine.models import QuoteResult, QuoteSpec, RateSet, RuleSet
from . import audit, insights, knowledge

Decision = Literal["approve", "reject", "send_back"]
DECIDERS = ("approver", "admin")


class ApprovalError(ValueError):
    pass


def _rate(rates: RateSet, key: str) -> Decimal | None:
    try:
        return rates.value(key)
    except KeyError:  # a rate set from before these rates existed: the check is simply off
        return None


def assess(
    s: Session,
    spec: QuoteSpec,
    result: QuoteResult,
    rules: RuleSet,
    rates: RateSet,
    exclude_id: int | None = None,
    flags: list[dict[str, Any]] | None = None,
    prediction: Any = None,
) -> dict[str, Any]:
    """Does this priced quote need approval, and why? Deterministic; reads the engine's result only."""
    if not result.ok or result.totals is None:
        return {"required": False, "reasons": []}
    reasons: list[dict[str, Any]] = []
    for f in flags if flags is not None else insights.unusual_flags(s, spec, result, exclude_id):
        reasons.append({"code": f"check:{f['code']}", "kind": "check", "title": f["title"], "message": f["message"]})

    t = result.totals
    from .learning import check

    ml = prediction or check(spec, result.as_of, t.subtotal_ex_vat, rates)
    if ml.novel:
        reasons.append(
            {
                "code": "ml_novel",
                "kind": "check",
                "title": "Unfamiliar specification",
                "message": "Outside the synthetic training distribution. Check production feasibility.",
            }
        )
    if ml.unusual:
        reasons.append(
            {
                "code": "ml_gap",
                "kind": "check",
                "title": "Unusual price",
                "message": f"{ml.pct:+.1f}% from the historical estimate. Review threshold {ml.threshold:g}%.",
            }
        )
    min_margin = _rate(rates, "approval_margin_min_pct")
    if min_margin is not None and t.margin_pct < min_margin:
        reasons.append({
            "code": "margin_below_approval", "kind": "threshold", "title": "Margin below the approval threshold",
            "message": f"Margin is {t.margin_pct}%, below the {min_margin}% set by rate approval_margin_min_pct.",
        })

    max_move = _rate(rates, "approval_override_max_pct")
    if max_move is not None and result.overrides_applied:
        from .quotes import run_price  # local import: quotes imports this module

        base = run_price(spec, rules, rates, result.as_of, [])
        if base.totals is not None and base.totals.subtotal_ex_vat:
            move = (t.subtotal_ex_vat - base.totals.subtotal_ex_vat) / base.totals.subtotal_ex_vat * 100
            if abs(move) > max_move:
                reasons.append({
                    "code": "override_beyond_threshold", "kind": "threshold", "title": "Overrides move the price a lot",
                    "message": f"Overrides move the price by {move:+.1f}% (engine £{base.totals.subtotal_ex_vat}, quoted £{t.subtotal_ex_vat}). "
                               f"The limit without approval is {max_move}% (rate approval_override_max_pct).",
                    "pct": str(move.quantize(Decimal("0.1"))),
                })
    return {"required": bool(reasons), "reasons": reasons}


def fingerprint(q: Quote) -> str:
    body = json.dumps({"spec": q.spec, "overrides": q.overrides or [], "total": q.total_pence}, sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def assess_saved(s: Session, q: Quote) -> dict[str, Any]:
    """Assess a saved quote with the live thresholds and the live history (excluding itself)."""
    spec = QuoteSpec.model_validate(q.spec)
    result = QuoteResult.model_validate(q.result)
    return assess(s, spec, result, knowledge.live_rules(s), knowledge.live_rates(s), exclude_id=q.id)


def is_approved(q: Quote) -> bool:
    a = q.approval or {}
    return a.get("state") == "approved" and a.get("fingerprint") == fingerprint(q)


def check_can_issue(s: Session, q: Quote) -> None:
    if is_approved(q):
        return
    a = assess_saved(s, q)
    if a["required"]:
        why = "; ".join(r["title"] for r in a["reasons"])
        raise ApprovalError(f"This quote needs approval before it can be issued ({why}). Send it for approval.")


def request(s: Session, q: Quote, user: str, role: str, note: str = "") -> Quote:
    if q.status not in ("draft",):
        raise ApprovalError(f"only a draft can be sent for approval (this quote is {q.status.replace('_', ' ')})")
    if not q.ok:
        raise ApprovalError("a blocked quote cannot be sent for approval")
    a = assess_saved(s, q)
    if not a["required"]:
        raise ApprovalError("this quote does not need approval; it can be issued directly")
    before = q.status
    q.approval = {
        "state": "pending", "reasons": a["reasons"], "requested_by": user, "requested_at": utcnow().isoformat(timespec="seconds"),
        "request_note": note, "fingerprint": fingerprint(q), "history": list((q.approval or {}).get("history", [])),
    }
    q.status = "awaiting_approval"
    audit.log(s, user, role, "approval_requested", "quote", q.number, {"status": before},
              {"status": q.status, "reasons": [r["code"] for r in a["reasons"]]}, note)
    return q


def decide(s: Session, q: Quote, decision: Decision, user: str, role: str, note: str = "") -> Quote:
    if role not in DECIDERS:
        raise knowledge.PermissionDenied("only an approver or admin can decide on a quote")
    if q.status != "awaiting_approval":
        raise ApprovalError(f"this quote is {q.status.replace('_', ' ')}, not awaiting approval")
    a = dict(q.approval or {})
    if user in (q.created_by, a.get("requested_by")):
        raise knowledge.PermissionDenied("the person who built this quote cannot approve it")
    if decision in ("reject", "send_back") and len(note.strip()) < 3:
        raise ApprovalError("give a reason so the designer knows what to change")
    if a.get("fingerprint") != fingerprint(q):
        raise ApprovalError("the quote changed after it was sent for approval; ask for it to be sent again")
    state, status, action = {
        "approve": ("approved", "approved", "quote_approved"),
        "reject": ("rejected", "rejected", "quote_rejected"),
        "send_back": ("sent_back", "draft", "quote_sent_back"),
    }[decision]
    before = q.status
    entry = {"state": state, "by": user, "at": utcnow().isoformat(timespec="seconds"), "note": note}
    a.update({"state": state, "decided_by": user, "decided_at": entry["at"], "decision_note": note,
              "history": [*a.get("history", []), entry]})
    q.approval = a
    q.status = status
    audit.log(s, user, role, action, "quote", q.number, {"status": before},
              {"status": status, "reasons": [r["code"] for r in a.get("reasons", [])]}, note)
    return q


def void_if_changed(s: Session, q: Quote, user: str, role: str) -> None:
    """Called after a saved quote changes. An approval or pending request no longer matches, so it lapses."""
    a = q.approval or {}
    if q.status in ("awaiting_approval", "approved") and a.get("fingerprint") != fingerprint(q):
        before = q.status
        q.approval = {**a, "state": "voided", "history": [*a.get("history", []),
                      {"state": "voided", "by": user, "at": utcnow().isoformat(timespec="seconds"), "note": "quote edited"}]}
        q.status = "draft"
        audit.log(s, user, role, "approval_voided", "quote", q.number, {"status": before}, {"status": "draft"},
                  "the quote was edited after it was sent for approval")


def waiting(s: Session) -> list[Quote]:
    return list(s.scalars(select(Quote).where(Quote.status == "awaiting_approval").order_by(Quote.updated_at)))


def recently_decided(s: Session, limit: int = 10) -> list[Quote]:
    rows = s.scalars(select(Quote).where(Quote.status.in_(("approved", "rejected", "issued", "draft"))).order_by(Quote.updated_at.desc()).limit(300))
    return [q for q in rows if (q.approval or {}).get("decided_by")][:limit]


__all__ = ["ApprovalError", "assess", "assess_saved", "check_can_issue", "decide", "fingerprint", "is_approved", "request",
           "void_if_changed", "waiting", "recently_decided"]
