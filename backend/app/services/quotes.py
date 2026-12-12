"""Quotes: price, save, reopen with the original versions, re-price, history (HIS)."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import OverrideRecord, Quote
from ..engine.models import Override, QuoteResult, QuoteSpec, RateSet, RuleSet
from ..engine.pricing import price
from . import audit, knowledge

log = logging.getLogger("pike.pricing")

STATUSES = ("draft", "awaiting_approval", "approved", "issued", "rejected", "accepted", "lost")
# Statuses set only by the approval actions (request / approve / reject / send back), never directly.
APPROVAL_STATUSES = ("awaiting_approval", "approved", "rejected")


class QuoteError(ValueError):
    pass


def pence(v: Decimal | str | None) -> int:
    if v is None:
        return 0
    return int((Decimal(str(v)) * 100).to_integral_value())


def spec_hash(spec: QuoteSpec) -> str:
    return hashlib.sha256(spec.model_dump_json().encode()).hexdigest()[:12]


def run_price(spec: QuoteSpec, rules: RuleSet, rates: RateSet, as_of: date, overrides: list[Override] | None = None) -> QuoteResult:
    """Price and write one structured log line (NFR-11)."""
    t0 = time.perf_counter()
    result = price(spec, rules, rates, as_of, overrides)
    ms = (time.perf_counter() - t0) * 1000
    log.info(
        json.dumps(
            {
                "event": "price",
                "spec_hash": spec_hash(spec),
                "rules_version": rules.version,
                "rates_version": rates.version,
                "ok": result.ok,
                "total_ex_vat": str(result.totals.subtotal_ex_vat) if result.totals else None,
                "duration_ms": round(ms, 2),
            }
        )
    )
    return result


def price_live(s: Session, spec: QuoteSpec, as_of: date | None = None, overrides: list[Override] | None = None) -> QuoteResult:
    return run_price(spec, knowledge.live_rules(s), knowledge.live_rates(s), as_of or date.today(), overrides)


def swatch_band(n: int) -> str:
    if n <= 15:
        return "1-15"
    if n <= 30:
        return "16-30"
    if n <= 50:
        return "31-50"
    if n <= 80:
        return "51-80"
    return "81+"


def override_attrs(spec: QuoteSpec, distinct: int) -> dict[str, Any]:
    return {
        "cover": spec.cover,
        "binding": spec.binding,
        "eco_build": "yes" if spec.eco_build else "no",
        "edge_finish": spec.edge_finish,
        "book_type": spec.book_type,
        "swatch_band": swatch_band(distinct),
        "customer": spec.customer_name,
    }


def _next_number(s: Session, year: int) -> str:
    n = s.scalar(select(func.count()).select_from(Quote).where(Quote.number.like(f"Q-{year}-%"))) or 0
    while True:
        n += 1
        num = f"Q-{year}-{n:04d}"
        if not s.scalar(select(Quote.id).where(Quote.number == num)):
            return num


def _apply_result(q: Quote, spec: QuoteSpec, result: QuoteResult, overrides: list[Override]) -> None:
    q.spec = spec.model_dump(mode="json")
    q.overrides = [o.model_dump(mode="json") for o in overrides]
    q.customer_name = spec.customer_name
    q.as_of = result.as_of
    q.rules_version = result.rules_version
    q.rates_version = result.rates_version
    q.result = result.model_dump(mode="json")
    q.ok = result.ok
    q.books = spec.books
    q.book_type = spec.book_type
    q.distinct_swatches = int(result.derived.get("distinct_swatches", 0))
    q.total_pence = pence(result.totals.subtotal_ex_vat) if result.totals else 0
    q.price_per_book_pence = pence(result.totals.price_per_book) if result.totals else 0


def _record_overrides(
    s: Session, q: Quote, spec: QuoteSpec, result: QuoteResult, new: list[Override], old: list[dict[str, Any]], user: str, role: str,
    rules: RuleSet, rates: RateSet, synthetic: bool = False,
) -> None:
    old_keys = {(o["target"], str(Decimal(str(o["new_value"])))) for o in old}
    fresh = [o for o in new if (o.target, str(o.new_value)) not in old_keys]
    if not fresh:
        return
    base = run_price(spec, rules, rates, result.as_of, [])
    base_total = base.totals.subtotal_ex_vat if base.totals else Decimal(0)
    new_total = result.totals.subtotal_ex_vat if result.totals else Decimal(0)
    pct = float((new_total - base_total) / base_total * 100) if base_total else 0.0
    lines = {ln.id: ln for ln in result.lines}
    for o in fresh:
        if o.target == "total":
            original = base_total
        elif o.target == "margin_pct":
            original = base.totals.margin_pct if base.totals else Decimal(0)
        else:
            ln = lines.get(o.target)
            original = ln.original_total if ln is not None and ln.original_total is not None else Decimal(0)
        rule_ids = sorted({src.id for ln in result.lines for src in ln.sources if src.kind == "rule"})
        rec = OverrideRecord(
            quote_id=q.id,
            target=o.target,
            original_pence=pence(original) if o.target != "margin_pct" else int(Decimal(str(original)) * 100),
            new_pence=pence(o.new_value) if o.target != "margin_pct" else int(o.new_value * 100),
            pct_change=round(pct, 3),
            reason_category=o.reason_category,
            reason=o.reason,
            user=user,
            attrs=override_attrs(spec, int(result.derived.get("distinct_swatches", 0))),
            rule_ids=rule_ids,
            synthetic=synthetic,
        )
        s.add(rec)
        if not synthetic:
            audit.log(
                s, user, role, "override", "quote", q.number,
                {"target": o.target, "value": str(original)},
                {"target": o.target, "value": str(o.new_value)},
                f"{o.reason_category}: {o.reason}",
            )


def save_quote(
    s: Session,
    spec: QuoteSpec,
    overrides: list[Override],
    user: str,
    role: str,
    quote_id: int | None = None,
    status: str | None = None,
    as_of: date | None = None,
    synthetic: bool = False,
    created_at: Any = None,
) -> Quote:
    rules, rates = knowledge.live_rules(s), knowledge.live_rates(s)
    as_of = as_of or date.today()
    result = run_price(spec, rules, rates, as_of, overrides)
    if quote_id is not None:
        q = s.get(Quote, quote_id)
        if q is None:
            raise QuoteError("quote not found")
        if q.status in ("issued","accepted","lost"):
            raise QuoteError("Duplicate an issued quote before editing it.")
        before = {"total": str(Decimal(q.total_pence) / 100), "rules": q.rules_version, "rates": q.rates_version}
        old_overrides = list(q.overrides or [])
        _apply_result(q, spec, result, overrides)
        from . import approval  # local import: approval -> insights -> quotes

        approval.void_if_changed(s, q, user, role)
        s.flush()
        if status:
            set_status(s, q, status, user, role)
        _record_overrides(s, q, spec, result, overrides, old_overrides, user, role, rules, rates, synthetic)
        if not synthetic:
            audit.log(s, user, role, "quote_saved", "quote", q.number, before,
                      {"total": str(Decimal(q.total_pence) / 100), "rules": q.rules_version, "rates": q.rates_version})
        return q
    q = Quote(number=_next_number(s, as_of.year), status="draft", created_by=user, synthetic=synthetic)
    if created_at is not None:
        q.created_at = created_at
        q.updated_at = created_at
    _apply_result(q, spec, result, overrides)
    s.add(q)
    s.flush()
    _record_overrides(s, q, spec, result, overrides, [], user, role, rules, rates, synthetic)
    if not synthetic:
        audit.log(s, user, role, "quote_created", "quote", q.number, None,
                  {"total": str(Decimal(q.total_pence) / 100), "rules": q.rules_version, "rates": q.rates_version})
    if status and status != "draft":
        set_status(s, q, status, user, role)  # goes through the same approval check as a saved quote
    return q


def set_status(s: Session, q: Quote, status: str, user: str, role: str, lost_reason: str = "") -> Quote:
    if status not in STATUSES:
        raise QuoteError(f"status must be one of {', '.join(STATUSES)}")
    if status in APPROVAL_STATUSES:
        raise QuoteError("use Send for approval, Approve, Reject or Send back to change the approval status")
    if status == "lost" and not lost_reason.strip() and not q.lost_reason:
        raise QuoteError("a lost quote needs a reason")
    if status in ("issued", "accepted") and not q.ok:
        raise QuoteError("a blocked quote cannot be issued")
    if status == q.status:
        return q
    if q.status in ("issued","accepted","lost") and status=="draft":
        raise QuoteError("Duplicate an issued quote to start a new draft.")
    if status in ("accepted","lost") and q.status != "issued":
        raise QuoteError("only an issued quote can be accepted or lost")
    if status == "issued":
        from . import approval

        if q.status in ("awaiting_approval", "rejected"):
            raise QuoteError(f"a quote that is {q.status.replace('_', ' ')} cannot be issued")
        try:
            approval.check_can_issue(s, q)
        except approval.ApprovalError as exc:
            raise QuoteError(str(exc)) from exc
    before = q.status
    q.status = status
    if status == "lost":
        q.lost_reason = lost_reason or q.lost_reason
    audit.log(s, user, role, "status_changed", "quote", q.number, {"status": before}, {"status": status}, lost_reason)
    return q


def get_quote(s: Session, quote_id: int) -> Quote:
    q = s.get(Quote, quote_id)
    if q is None:
        raise QuoteError("quote not found")
    return q


def spec_of(q: Quote) -> QuoteSpec:
    return QuoteSpec.model_validate(q.spec)


def overrides_of(q: Quote) -> list[Override]:
    return [Override.model_validate(o) for o in (q.overrides or [])]


def reproduce(s: Session, q: Quote) -> QuoteResult:
    """Recalculate a saved quote with the exact versions and date it used (HIS-02)."""
    rules = knowledge.rules_at(s, q.rules_version)
    rates = knowledge.rates_at(s, q.rates_version)
    return run_price(spec_of(q), rules, rates, q.as_of, overrides_of(q))


def reprice_current(s: Session, q: Quote) -> dict[str, Any]:
    """Old vs new totals with the live versions, explained line by line (HIS-04)."""
    old = QuoteResult.model_validate(q.result)
    new = run_price(spec_of(q), knowledge.live_rules(s), knowledge.live_rates(s), q.as_of, overrides_of(q))
    old_lines = {ln.id: ln for ln in old.lines}
    new_lines = {ln.id: ln for ln in new.lines}
    changes = []
    for lid in list(old_lines) + [k for k in new_lines if k not in old_lines]:
        a, b = old_lines.get(lid), new_lines.get(lid)
        ta = a.total if a else Decimal(0)
        tb = b.total if b else Decimal(0)
        if ta == tb:
            continue
        why = []
        srcs_a = {(x.kind, x.id): x.version for x in (a.sources if a else [])}
        srcs_b = {(x.kind, x.id): x.version for x in (b.sources if b else [])}
        for key in set(srcs_a) | set(srcs_b):
            va, vb = srcs_a.get(key), srcs_b.get(key)
            if va != vb:
                if va is None:
                    why.append(f"{key[0]} {key[1]} now applies (v{vb})")
                elif vb is None:
                    why.append(f"{key[0]} {key[1]} no longer applies")
                else:
                    why.append(f"{key[0]} {key[1]} changed v{va} to v{vb}")
        if not why:
            why.append("knock-on effect of other changes")
        changes.append(
            {
                "line_id": lid,
                "description": (b or a).description if (b or a) else lid,  # type: ignore[union-attr]
                "old": str(ta),
                "new": str(tb),
                "delta": str(tb - ta),
                "why": sorted(why),
            }
        )
    return {
        "old_versions": {"rules": old.rules_version, "rates": old.rates_version},
        "new_versions": {"rules": new.rules_version, "rates": new.rates_version},
        "old_total": str(old.totals.subtotal_ex_vat) if old.totals else None,
        "new_total": str(new.totals.subtotal_ex_vat) if new.totals else None,
        "delta": str(new.totals.subtotal_ex_vat - old.totals.subtotal_ex_vat) if (old.totals and new.totals) else None,
        "new_ok": new.ok,
        "new_rules_applied": [f.model_dump() for f in new.rules_applied],
        "changes": changes,
    }


def list_quotes(
    s: Session,
    search: str = "",
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_value: Decimal | None = None,
    max_value: Decimal | None = None,
    golden: bool | None = None,
    limit: int = 100,
    offset: int = 0,
    web_only: bool = False,
) -> tuple[list[Quote], int]:
    q = select(Quote)
    if web_only:
        from ..db import Enquiry

        q = q.where(Quote.id.in_(select(Enquiry.quote_id).where(Enquiry.source.in_(("chat", "form")), Enquiry.quote_id.is_not(None))))
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(func.lower(Quote.customer_name).like(like), func.lower(Quote.number).like(like)))
    if status:
        q = q.where(Quote.status == status)
    if date_from:
        q = q.where(Quote.as_of >= date_from)
    if date_to:
        q = q.where(Quote.as_of <= date_to)
    if min_value is not None:
        q = q.where(Quote.total_pence >= pence(min_value))
    if max_value is not None:
        q = q.where(Quote.total_pence <= pence(max_value))
    if golden is not None:
        q = q.where(Quote.golden == golden)
    total = s.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = list(s.scalars(q.order_by(Quote.created_at.desc(), Quote.id.desc()).limit(limit).offset(offset)))
    return rows, total


def set_golden(s: Session, q: Quote, golden: bool, user: str, role: str) -> Quote:
    if role not in ("admin", "approver"):
        raise knowledge.PermissionDenied("only an admin can flag golden quotes")
    if q.golden != golden:
        audit.log(s, user, role, "golden_flag", "quote", q.number, {"golden": q.golden}, {"golden": golden})
        q.golden = golden
    return q
