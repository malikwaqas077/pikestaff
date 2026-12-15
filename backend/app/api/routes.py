"""REST API (INT-01). Validation by Pydantic, demo roles by header, OpenAPI at /docs.

Money is always sent as strings so no float rounding creeps in on the way out.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Enquiry, OverrideRecord, Quote, RuleSuggestion
from ..engine.models import Override, QuoteResult, QuoteSpec
from ..engine.validate import RuleSetInvalid
from ..seedload import SEED_DIR, example_spec, load_yaml
from ..services import approval, audit, impact, insights, intake, knowledge, learning, pdf, quotes, requests
from ..services.capture import norm
from ..services.llm import RateLimiter, ReplayLLM

router = APIRouter(prefix="/api")

DEMO_USERS: dict[str, dict[str, str]] = {
    "sam.designer": {"name": "Sam (designer)", "role": "designer"},
    "alex.admin": {"name": "Alex (rules admin)", "role": "admin"},
    "jo.approver": {"name": "Jo (approver)", "role": "approver"},
}
Role = Literal["designer", "admin", "approver"]


# --------------------------------------------------------------------- deps


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.db.session() as s:
        yield s


SessionDep = Annotated[Session, Depends(get_session)]


class Actor(BaseModel):
    user: str
    role: Role


def get_actor(x_pike_user: Annotated[str | None, Header()] = None) -> Actor:
    """Demo login: the header names one of the demo users. Not production auth (NFR-06)."""
    user = x_pike_user or "sam.designer"
    info = DEMO_USERS.get(user)
    if info is None:
        raise HTTPException(401, f"unknown demo user '{user}'")
    return Actor(user=user, role=info["role"])  # type: ignore[arg-type]


ActorDep = Annotated[Actor, Depends(get_actor)]


def guard(fn: Any, *a: Any, **kw: Any) -> Any:
    try:
        return fn(*a, **kw)
    except RuleSetInvalid as exc:
        raise HTTPException(422, {"message": "The change failed validation", "errors": exc.errors}) from exc
    except knowledge.PermissionDenied as exc:
        raise HTTPException(403, str(exc)) from exc
    except (knowledge.KnowledgeError, quotes.QuoteError, approval.ApprovalError) as exc:
        raise HTTPException(400, str(exc)) from exc


def dump(model: Any) -> Any:
    return model.model_dump(mode="json")


# ------------------------------------------------------------------- schemas


class PriceRequest(BaseModel):
    spec: QuoteSpec
    overrides: list[Override] = Field(default_factory=list)
    quote_id: int | None = None
    as_of: date | None = None


class Origin(BaseModel):
    source: Literal["email","phone","form","chat"]="email"
    text: str = Field(min_length=1,max_length=20000)
    id: int | None = None


class SaveQuoteRequest(BaseModel):
    origin: Origin | None = None
    spec: QuoteSpec
    overrides: list[Override] = Field(default_factory=list)
    status: Literal["draft", "issued"] | None = None


class StatusRequest(BaseModel):
    status: Literal["draft", "issued", "accepted", "lost"]
    lost_reason: str = ""


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject", "send_back"]
    note: str = Field(default="", max_length=1000)


class NoteRequest(BaseModel):
    note: str = Field(default="", max_length=1000)


class DraftRequest(BaseModel):
    payload: dict[str, Any] | None = None
    note: str = Field(default="", max_length=1000)


class PayloadRequest(BaseModel):
    payload: dict[str, Any]
    note: str | None = Field(default=None, max_length=1000)


class IntakeRequest(Origin):
    pass


class GoldenRequest(BaseModel):
    golden: bool


# ---------------------------------------------------------------------- meta


@router.get("/health", tags=["meta"])
def health(s: SessionDep) -> dict[str, Any]:
    return {"ok": True, "rules_version": knowledge.live_row(s, "rules").version, "rates_version": knowledge.live_row(s, "rates").version}


@router.get("/meta", tags=["meta"])
def meta(request: Request, s: SessionDep) -> dict[str, Any]:
    return {
        "users": [{"id": k, **v} for k, v in DEMO_USERS.items()],
        "rules_version": knowledge.live_row(s, "rules").version,
        "rates_version": knowledge.live_row(s, "rates").version,
        "ai_available": request.app.state.llm is not None,
        "ai_model": request.app.state.llm.name if request.app.state.llm else None,
        "notice": "Prototype. All costs are estimates and all history is synthetic demo data. Demo roles are not real logins.",
        "today": date.today().isoformat(),
    }


@router.get("/options", tags=["configure"])
def options(s: SessionDep) -> dict[str, Any]:
    """Form options come from the live rule set (CFG-03)."""
    rules = knowledge.live_rules(s)
    disallow = [
        {"rule_id": r.id, "version": r.version, "field": r.effect.field, "values": r.effect.values, "when": r.condition, "message": r.message}
        for r in rules.rules if r.enabled and r.effect.action == "disallow"
    ]
    return {"version": rules.version, "options": {k: [dump(o) for o in v] for k, v in rules.options.items()}, "disallow": disallow}


@router.get("/example-spec", tags=["configure"])
def get_example() -> dict[str, Any]:
    return dump(example_spec())


# --------------------------------------------------------------------- price


def _price_payload(s: Session, spec: QuoteSpec, result: QuoteResult, quote_id: int | None, prior: Any = None) -> dict[str, Any]:
    flags = insights.unusual_flags(s, spec, result, exclude_id=quote_id)
    similar = insights.similar_quotes(s, spec, int(result.derived.get("distinct_swatches", 0)), exclude_id=quote_id, k=5) if result.derived else []
    prediction = learning.check(spec, result.as_of, result.totals.subtotal_ex_vat, knowledge.live_rates(s), prior) if result.totals else None
    needs = approval.assess(s, spec, result, knowledge.live_rules(s), knowledge.live_rates(s), exclude_id=quote_id, flags=flags, prediction=prediction)
    return {
        "result": dump(result),
        "flags": flags,
        "similar": similar[:3],
        "ml_similar": similar,
        "ml_check": prediction.model_dump() if prediction else None,
        "approval_check": needs,
    }


@router.post("/price", tags=["configure"])
def price_spec(req: PriceRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    """Price a spec and audit the historical check without saving a quote."""
    prior = learning.estimate(req.spec, req.as_of or date.today())
    result = quotes.price_live(s, req.spec, req.as_of, req.overrides)
    output = _price_payload(s, req.spec, result, req.quote_id, prior)
    learning.record(s, actor.user, actor.role, "ml_check", output["ml_check"] or {"blocked": True})
    return output


# -------------------------------------------------------------------- quotes


def _quote_summary(q: Quote) -> dict[str, Any]:
    return {
        "id": q.id, "number": q.number, "status": q.status, "customer": q.customer_name, "as_of": q.as_of.isoformat(),
        "books": q.books, "book_type": q.book_type, "distinct_swatches": q.distinct_swatches,
        "total_ex_vat": f"{Decimal(q.total_pence) / 100:.2f}", "price_per_book": f"{Decimal(q.price_per_book_pence) / 100:.2f}",
        "rules_version": q.rules_version, "rates_version": q.rates_version, "golden": q.golden, "synthetic": q.synthetic,
        "ok": q.ok, "overridden": bool(q.overrides), "lost_reason": q.lost_reason, "created_by": q.created_by,
        "created_at": q.created_at.isoformat(timespec="seconds"), "updated_at": q.updated_at.isoformat(timespec="seconds"),
    }


def _quote_full(s: Session, q: Quote) -> dict[str, Any]:
    spec = quotes.spec_of(q)
    result = QuoteResult.model_validate(q.result)
    original=s.scalar(select(Enquiry).where(Enquiry.quote_id==q.id))
    return {**_quote_summary(q), "origin":{"id":original.id,"source":original.source,"text":original.text,"received":original.created_at,"reviewed_at":original.reviewed_at,"reviewed_by":original.reviewed_by} if original else None, "spec": q.spec, "overrides": q.overrides, "flag_reviews": q.flag_reviews or {},
            "approval": q.approval or {}, "approved": approval.is_approved(q), **_price_payload(s, spec, result, q.id)}


@router.get("/quotes", tags=["quotes"])
def list_quotes(
    s: SessionDep,
    search: str = "",
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_value: Decimal | None = None,
    max_value: Decimal | None = None,
    golden: bool | None = None,
    source: Literal["web"] | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    rows, total = quotes.list_quotes(s, search, status, date_from, date_to, min_value, max_value, golden, limit, offset, web_only=source == "web")
    web = requests.web_quote_ids(s, [q.id for q in rows])
    return {"total": total, "items": [{**_quote_summary(q), "web_source": web.get(q.id)} for q in rows]}


@router.post("/quotes", tags=["quotes"], status_code=201)
def create_quote(req: SaveQuoteRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    q = guard(quotes.save_quote, s, req.spec, req.overrides, actor.user, actor.role, status=req.status)
    if req.origin:
        origin=req.origin
        if origin.id is not None:
            entry=s.get(Enquiry,origin.id)
            if not entry or entry.quote_id or entry.text!=origin.text or entry.source!=origin.source:
                raise HTTPException(409,"This enquiry changed or was already assigned.")
        else:
            entry=Enquiry(source=origin.source,text=origin.text)
            s.add(entry)
        entry.quote_id=q.id
        s.flush()
        audit.log(s,actor.user,actor.role,"enquiry_attached","quote",q.number,after={"source":entry.source,"id":entry.id})
    return _quote_full(s, q)


@router.get("/quotes/{quote_id}", tags=["quotes"])
def get_quote(quote_id: int, s: SessionDep) -> dict[str, Any]:
    return _quote_full(s, guard(quotes.get_quote, s, quote_id))


@router.put("/quotes/{quote_id}", tags=["quotes"])
def update_quote(quote_id: int, req: SaveQuoteRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    q = guard(quotes.save_quote, s, req.spec, req.overrides, actor.user, actor.role, quote_id=quote_id, status=req.status)
    return _quote_full(s, q)


@router.post("/quotes/{quote_id}/duplicate", tags=["quotes"], status_code=201)
def duplicate_quote(quote_id: int, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    src = guard(quotes.get_quote, s, quote_id)
    q = guard(quotes.save_quote, s, quotes.spec_of(src), [], actor.user, actor.role, status="draft")
    audit.log(s, actor.user, actor.role, "quote_duplicated", "quote", q.number, {"from": src.number}, None)
    return _quote_full(s, q)


@router.post("/quotes/{quote_id}/status", tags=["quotes"])
def change_status(quote_id: int, req: StatusRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    q = guard(quotes.get_quote, s, quote_id)
    guard(quotes.set_status, s, q, req.status, actor.user, actor.role, req.lost_reason)
    return _quote_summary(q)


@router.post("/quotes/{quote_id}/request-approval", tags=["approvals"])
def request_approval(quote_id: int, req: NoteRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    """Send a flagged draft to a manager. Only quotes that need approval can be sent."""
    q = guard(quotes.get_quote, s, quote_id)
    guard(approval.request, s, q, actor.user, actor.role, req.note)
    return _quote_full(s, q)


@router.post("/quotes/{quote_id}/approval", tags=["approvals"])
def decide_approval(quote_id: int, req: ApprovalDecisionRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    """Approve, reject (with a reason) or send back (with a comment). The quote's author cannot decide."""
    q = guard(quotes.get_quote, s, quote_id)
    guard(approval.decide, s, q, req.decision, actor.user, actor.role, req.note)
    return _quote_full(s, q)


@router.get("/approvals/quotes", tags=["approvals"])
def quotes_waiting(s: SessionDep) -> dict[str, Any]:
    """Quotes waiting for a manager, with the reasons they were flagged, plus recent decisions."""
    def item(q: Quote) -> dict[str, Any]:
        return {**_quote_summary(q), "approval": q.approval or {}}
    return {"waiting": [item(q) for q in approval.waiting(s)], "recent": [item(q) for q in approval.recently_decided(s)]}


@router.get("/quotes/{quote_id}/reproduce", tags=["quotes"])
def reproduce(quote_id: int, s: SessionDep) -> dict[str, Any]:
    """Recalculate with the quote's original rule and rate versions (HIS-02)."""
    q = guard(quotes.get_quote, s, quote_id)
    again = quotes.reproduce(s, q)
    stored = QuoteResult.model_validate(q.result)
    same = dump(again) == dump(stored)
    return {
        "identical": same,
        "versions": {"rules": q.rules_version, "rates": q.rates_version},
        "stored_total": str(stored.totals.subtotal_ex_vat) if stored.totals else None,
        "recalculated_total": str(again.totals.subtotal_ex_vat) if again.totals else None,
    }


@router.get("/quotes/{quote_id}/reprice", tags=["quotes"])
def reprice(quote_id: int, s: SessionDep) -> dict[str, Any]:
    """Old and new totals side by side with the live rules (HIS-04)."""
    return quotes.reprice_current(s, guard(quotes.get_quote, s, quote_id))


@router.get("/quotes/{quote_id}/pdf", tags=["quotes"], response_class=Response)
def quote_pdf(quote_id: int, s: SessionDep, view: Literal["internal", "customer"] = "internal") -> Response:
    q = guard(quotes.get_quote, s, quote_id)
    result = QuoteResult.model_validate(q.result)
    if not result.ok:
        raise HTTPException(400, "a blocked quote has no PDF")
    if view == "customer" and q.status not in ("issued", "accepted", "lost"):
        if q.created_by == "customer.chat":
            raise HTTPException(400,"Issue this quote before sharing the customer PDF.")
        guard(approval.check_can_issue, s, q)
    data = pdf.render(q.number, q.status, quotes.spec_of(q), result, knowledge.rules_at(s, q.rules_version), view)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{q.number}-{view}.pdf"'})


EXPORT_SCHEMA_VERSION = "1.0"


@router.get("/quotes/{quote_id}/export", tags=["integration"])
def export_quote(quote_id: int, s: SessionDep) -> dict[str, Any]:
    """Stable JSON for a future ERP or accounts link (INT-02). Money in pence."""
    q = guard(quotes.get_quote, s, quote_id)
    r = QuoteResult.model_validate(q.result)
    return {
        "schema": "pike.quote.export", "schema_version": EXPORT_SCHEMA_VERSION,
        "quote_number": q.number, "status": q.status, "customer": {"name": q.customer_name, "reference": q.spec.get("customer_reference", "")},
        "issued_on": q.as_of.isoformat(), "valid_until": r.validity_date.isoformat() if r.validity_date else None,
        "currency": "GBP", "books": q.books, "book_type": q.book_type,
        "versions": {"rules": q.rules_version, "rates": q.rates_version},
        "totals_pence": {
            "ex_vat": quotes.pence(r.totals.subtotal_ex_vat) if r.totals else None,
            "vat": quotes.pence(r.totals.vat) if r.totals else None,
            "inc_vat": quotes.pence(r.totals.total_inc_vat) if r.totals else None,
            "per_book_ex_vat": quotes.pence(r.totals.price_per_book) if r.totals else None,
        },
        "lead_time_working_days": r.lead_time.lead_time_days if r.lead_time else None,
        "lines": [{"id": ln.id, "category": ln.category, "description": ln.description, "quantity": str(ln.quantity), "unit": ln.unit,
                   "total_pence": quotes.pence(ln.total)} for ln in r.lines],
        "spec": q.spec,
    }


@router.get("/schema/quote-export", tags=["integration"])
def export_schema() -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Pike quote export", "type": "object",
        "required": ["schema", "schema_version", "quote_number", "status", "currency", "totals_pence", "lines", "versions"],
        "properties": {
            "schema": {"const": "pike.quote.export"}, "schema_version": {"const": EXPORT_SCHEMA_VERSION},
            "quote_number": {"type": "string", "pattern": "^Q-\\d{4}-\\d{4}$"},
            "status": {"enum": list(quotes.STATUSES)}, "currency": {"const": "GBP"},
            "versions": {"type": "object", "properties": {"rules": {"type": "integer"}, "rates": {"type": "integer"}}},
            "totals_pence": {"type": "object", "properties": {k: {"type": ["integer", "null"]} for k in ("ex_vat", "vat", "inc_vat", "per_book_ex_vat")}},
            "lines": {"type": "array", "items": {"type": "object", "required": ["id", "category", "total_pence"]}},
        },
    }


@router.post("/quotes/{quote_id}/golden", tags=["quotes"])
def golden_flag(quote_id: int, req: GoldenRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    q = guard(quotes.get_quote, s, quote_id)
    guard(quotes.set_golden, s, q, req.golden, actor.user, actor.role)
    return _quote_summary(q)


@router.post("/quotes/{quote_id}/flags/{code}/check", tags=["insights"])
def check_flag(quote_id: int, code: str, req: NoteRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    q = guard(quotes.get_quote, s, quote_id)
    insights.review_flag(s, q, code, req.note, actor.user, actor.role)
    return {"flag_reviews": q.flag_reviews}


@router.get("/overrides", tags=["quotes"])
def list_overrides(
    s: SessionDep, rule: str | None = None, category: str | None = None, date_from: date | None = None,
    date_to: date | None = None, limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> dict[str, Any]:
    """Override history, queryable by rule, reason category and date (OVR-03)."""
    rows = list(s.scalars(select(OverrideRecord).order_by(OverrideRecord.id.desc())))
    out = []
    for r in rows:
        if category and r.reason_category != category:
            continue
        if rule and rule not in (r.rule_ids or []):
            continue
        if date_from and r.created_at.date() < date_from:
            continue
        if date_to and r.created_at.date() > date_to:
            continue
        q = s.get(Quote, r.quote_id)
        out.append({"id": r.id, "quote_id": r.quote_id, "quote_number": q.number if q else None, "target": r.target,
                    "original": f"{r.original_pence / 100:.2f}", "new": f"{r.new_pence / 100:.2f}", "pct_change": r.pct_change,
                    "reason_category": r.reason_category, "reason": r.reason, "user": r.user, "attrs": r.attrs,
                    "rule_ids": r.rule_ids, "synthetic": r.synthetic, "created_at": r.created_at.isoformat(timespec="seconds")})
        if len(out) >= limit:
            break
    return {"total": len(out), "items": out}


# ----------------------------------------------------------- rules and rates


def _version_summary(row: Any) -> dict[str, Any]:
    return {"kind": row.kind, "version": row.version, "status": row.status, "author": row.author, "approver": row.approver,
            "note": row.note, "review_note": row.review_note, "based_on": row.based_on,
            "created_at": row.created_at.isoformat(timespec="seconds"),
            "submitted_at": row.submitted_at.isoformat(timespec="seconds") if row.submitted_at else None,
            "decided_at": row.decided_at.isoformat(timespec="seconds") if row.decided_at else None,
            "effective_from": row.effective_from.isoformat(timespec="seconds") if row.effective_from else None}


KindPath = Literal["rules", "rates"]


@router.get("/knowledge/{kind}/versions", tags=["admin"])
def versions(kind: KindPath, s: SessionDep) -> list[dict[str, Any]]:
    return [_version_summary(r) for r in knowledge.list_versions(s, kind)]


@router.get("/knowledge/{kind}/diff", tags=["admin"])
def diff(kind: KindPath, a: int, b: int, s: SessionDep) -> dict[str, Any]:
    return {"a": a, "b": b, "changes": guard(knowledge.diff_versions, s, kind, a, b)}


@router.get("/knowledge/{kind}/live", tags=["admin"])
def live(kind: KindPath, s: SessionDep) -> dict[str, Any]:
    row = knowledge.live_row(s, kind)
    return {**_version_summary(row), "payload": row.payload}


@router.get("/knowledge/{kind}/{version}", tags=["admin"])
def get_version(kind: KindPath, version: int, s: SessionDep) -> dict[str, Any]:
    row = guard(knowledge.get_row, s, kind, version)
    return {**_version_summary(row), "payload": row.payload}


@router.post("/knowledge/{kind}/drafts", tags=["admin"], status_code=201)
def new_draft(kind: KindPath, req: DraftRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    row = guard(knowledge.create_draft, s, kind, actor.user, actor.role, req.payload, req.note)
    return {**_version_summary(row), "payload": row.payload}


@router.put("/knowledge/{kind}/{version}", tags=["admin"])
def edit_draft(kind: KindPath, version: int, req: PayloadRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    row = guard(knowledge.update_draft, s, kind, version, actor.user, actor.role, req.payload, req.note)
    return {**_version_summary(row), "payload": row.payload}


@router.post("/knowledge/{kind}/validate", tags=["admin"])
def validate_only(kind: KindPath, req: PayloadRequest, s: SessionDep) -> dict[str, Any]:
    """Check a payload without saving it (live feedback in the editors)."""
    try:
        knowledge.validate_payload(s, kind, req.payload, 0)
    except RuleSetInvalid as exc:
        return {"ok": False, "errors": exc.errors}
    return {"ok": True, "errors": []}


@router.post("/knowledge/{kind}/{version}/submit", tags=["approvals"])
def submit(kind: KindPath, version: int, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    return _version_summary(guard(knowledge.submit, s, kind, version, actor.user, actor.role))


@router.post("/knowledge/{kind}/{version}/approve", tags=["approvals"])
def approve(kind: KindPath, version: int, req: NoteRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    return _version_summary(guard(knowledge.approve, s, kind, version, actor.user, actor.role, req.note))


@router.post("/knowledge/{kind}/{version}/reject", tags=["approvals"])
def reject(kind: KindPath, version: int, req: NoteRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    if not req.note.strip():
        raise HTTPException(400, "a rejection needs a reason")
    return _version_summary(guard(knowledge.reject, s, kind, version, actor.user, actor.role, req.note))


@router.delete("/knowledge/{kind}/{version}", tags=["admin"], status_code=204)
def discard(kind: KindPath, version: int, s: SessionDep, actor: ActorDep) -> Response:
    guard(knowledge.discard, s, kind, version, actor.user, actor.role)
    return Response(status_code=204)


@router.get("/knowledge/{kind}/{version}/impact", tags=["approvals"])
def impact_check(kind: KindPath, version: int, s: SessionDep) -> dict[str, Any]:
    """Re-run every saved quote against the proposed version (IMP-01, IMP-02)."""
    return guard(impact.impact_report, s, kind, version)


@router.get("/knowledge/{kind}/{version}/export", tags=["admin"], response_class=Response)
def export_version(kind: KindPath, version: int, s: SessionDep, format: Literal["yaml", "json"] = "yaml") -> Response:
    if format == "json":
        import json

        row = guard(knowledge.get_row, s, kind, version)
        body = json.dumps({**row.payload, "version": row.version}, indent=2)
        return Response(body, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{kind}-v{version}.json"'})
    text = guard(knowledge.export_yaml, s, kind, version)
    return Response(text, media_type="application/x-yaml", headers={"Content-Disposition": f'attachment; filename="{kind}-v{version}.yaml"'})


@router.post("/knowledge/{kind}/import", tags=["admin"], status_code=201)
def import_version(kind: KindPath, s: SessionDep, actor: ActorDep, text: Annotated[str, Body(media_type="text/plain")]) -> dict[str, Any]:
    row = guard(knowledge.import_yaml, s, kind, text, actor.user, actor.role)
    return {**_version_summary(row), "payload": row.payload}


# --------------------------------------------------------------------- audit


@router.get("/audit", tags=["audit"])
def audit_log(s: SessionDep, limit: Annotated[int, Query(ge=1, le=1000)] = 200, entity: str | None = None) -> list[dict[str, Any]]:
    return [{"id": e.id, "at": e.at.isoformat(timespec="seconds"), "user": e.user, "role": e.role, "action": e.action, "entity": e.entity,
             "entity_id": e.entity_id, "before": e.before, "after": e.after, "note": e.note} for e in audit.list_events(s, limit, entity)]


# ------------------------------------------------------------------ insights


def _suggestion(r: RuleSuggestion) -> dict[str, Any]:
    return {"id": r.id, "key": r.key, "attribute": r.attribute, "value": r.value, "matching": r.matching, "total": r.total,
            "median_pct": r.median_pct, "proposed_rule": r.proposed_rule, "explanation": r.explanation,
            "explanation_by": r.explanation_by, "status": r.status}


@router.get("/insights/suggestions", tags=["insights"])
def suggestions(request: Request, s: SessionDep, refresh: bool = False, reword: bool = False) -> list[dict[str, Any]]:
    """Rule suggestions mined from designer overrides (AI-03). Numbers never come from the LLM."""
    have = list(s.scalars(select(RuleSuggestion)))
    if refresh or not have:
        explain = intake.explain_suggestion(request.app.state.llm) if reword else None
        have = insights.refresh_suggestions(s, explain)
    return [_suggestion(r) for r in sorted(have, key=lambda r: (r.status != "open", -r.matching))]


@router.post("/insights/suggestions/{sid}/dismiss", tags=["insights"])
def dismiss(sid: int, req: NoteRequest, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    return _suggestion(guard(insights.dismiss_suggestion, s, sid, actor.user, actor.role, req.note))


@router.post("/insights/suggestions/{sid}/draft", tags=["insights"], status_code=201)
def to_draft(sid: int, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    row = guard(insights.suggestion_to_draft, s, sid, actor.user, actor.role)
    return _version_summary(row)


# -------------------------------------------------------------------- intake


@router.get("/intake/samples", tags=["ai"])
def intake_samples() -> list[dict[str, Any]]:
    data: Any = load_yaml_list(SEED_DIR / "sample_emails.yaml")
    return list(data)


def load_yaml_list(path: Any) -> list[dict[str, Any]]:
    import yaml

    with open(path, encoding="utf-8") as fh:
        out: list[dict[str, Any]] = yaml.safe_load(fh)
    return out


@router.post("/intake", tags=["ai"])
def intake_extract(req: IntakeRequest, request: Request, s: SessionDep, actor: ActorDep) -> dict[str, Any]:
    """Enquiry to draft spec (AI-01). The designer must confirm before pricing."""
    llm = request.app.state.llm
    if llm is None and norm(req.text) in {norm(e["text"]) for e in intake_samples()}:
        # Offline demo only: the synthetic samples have stored answers, labelled as replay.
        llm = ReplayLLM()
    if llm is None:
        return {"available": False, "message": "AI intake unavailable, please fill the form."}
    limiter: RateLimiter = request.app.state.ai_limiter
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "local").split(",")[0].strip()
    ok, why = limiter.check(ip)
    if not ok:
        return {"available": False, "message": why}
    out = intake.extract_spec(req.text, knowledge.live_rules(s), llm)
    if not out.get("available") and request.app.state.selected=="local":
        llm=ReplayLLM()
        out=intake.extract_spec(req.text,knowledge.live_rules(s),llm)
        out["message"]="Ollama unavailable. Using replay for synthetic examples."
    intake.verify_material_prices(req.text, out)
    audit.log(s, actor.user, actor.role, "ai_intake", "intake", "-", None,
              {"model":llm.name,"prompt":"intake-v1","source":req.source,"fields": sorted(out.get("fields", {}).keys()), "dropped": len(out.get("dropped", []))}, req.source+" text not stored")
    return out


__all__ = ["router", "DEMO_USERS", "load_yaml"]
