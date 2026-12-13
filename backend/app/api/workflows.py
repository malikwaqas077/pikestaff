from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..db import Enquiry, JobActual
from ..engine.models import QuoteSpec
from ..seedload import SEED_DIR
from ..services import actuals, alternatives, audit, capture, chat, describe, knowledge, quotes, requests
from ..services.llm import LLMUnavailable
from .routes import ActorDep, SessionDep, guard

router = APIRouter(prefix="/api")


def admin(actor: ActorDep) -> None:
    if actor.role != "admin":
        raise HTTPException(403, "Rules admin required")


def limit(request: Request) -> None:
    ok, why = request.app.state.ai_limiter.check(request.client.host if request.client else "local")
    if not ok:
        raise HTTPException(429, why)


@router.post("/transcribe/{ext}")
def transcribe(
    ext: Literal["mp3", "wav", "m4a"],
    request: Request,
    s: SessionDep,
    actor: ActorDep,
    audio: bytes = Body(media_type="application/octet-stream", max_length=24_000_000, min_length=1),
) -> Any:
    limit(request)
    speech = request.app.state.speech
    if isinstance(speech, capture.SpeechService) and getattr(request.app.state.llm, "provider", None) != "cloud":
        import hashlib

        if hashlib.sha256(audio).hexdigest() != capture.sample_call()[0]:
            raise ValueError("Live audio is off in local and replay modes. Use the sample or paste a transcript.")
    segments = speech.transcribe(audio, ext)
    audit.log(s, actor.user, actor.role, "transcribed", "intake", "-", after={"model": speech.name, "segments": len(segments)}, note="audio not stored")
    return segments


@router.get("/capture")
def demos(actor: ActorDep) -> Any:
    admin(actor)
    return capture.public_demos()


class CaptureRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    segments: list[capture.Segment] | None = Field(default=None, max_length=2000)


@router.post("/capture")
def propose(req: CaptureRequest, request: Request, s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    limit(request)
    segments = [x.model_dump() for x in req.segments] if req.segments else None
    try:
        try:
            model, items = capture.propose(s, req.text, request.app.state.llm, segments)
        except LLMUnavailable:
            if request.app.state.selected != "local":
                raise
            from ..services.llm import ReplayLLM

            model, items = capture.propose(s, req.text, ReplayLLM(), segments)
            model += " · Ollama unavailable"
    except (LLMUnavailable, ValueError) as exc:
        audit.log(
            s, actor.user, actor.role, "capture_failed", "rules", "-", after={"prompt": capture.PROMPT, "model": getattr(request.app.state.llm, "name", None)}
        )
        return {"error": str(exc)}
    result = {"model": model, "prompt": capture.PROMPT, "items": items}
    audit.log(s, actor.user, actor.role, "rules_proposed", "rules", "-", after=result)
    return result


class DescribeRequest(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    previous: dict[str, Any] | None = None
    feedback: str = Field(default="", max_length=2000)
    taken: list[str] = Field(default_factory=list, max_length=200)


@router.get("/rules/describe/examples")
def describe_examples(actor: ActorDep) -> Any:
    admin(actor)
    return [e["text"] for e in describe.EXAMPLES]


@router.post("/rules/describe")
def describe_rule(req: DescribeRequest, request: Request, s: SessionDep, actor: ActorDep) -> Any:
    """Plain English in, one draft rule out, for the admin to check. Nothing is saved here."""
    admin(actor)
    limit(request)
    if req.previous and not req.feedback.strip():
        raise HTTPException(400, "Say what should change.")
    try:
        result = describe.draft(s, req.text, request.app.state.llm, req.previous, req.feedback, set(req.taken))
    except (LLMUnavailable, ValueError) as exc:
        audit.log(s, actor.user, actor.role, "rule_describe_failed", "rules", "-", after={"prompt": describe.PROMPT, "text": req.text})
        return {"error": str(exc), "unavailable": isinstance(exc, LLMUnavailable)}
    audit.log(
        s, actor.user, actor.role, "rule_drafted_from_text", "rules", result["rule"]["id"],
        after={"prompt": describe.PROMPT, "model": result["model"], "text": req.text, "feedback": req.feedback, "rule": result["rule"], "valid": result["error"] is None},
    )  # fmt: skip
    return result


class Review(BaseModel):
    source: str = Field(min_length=1, max_length=20000)
    rule: dict[str, Any]
    decision: Literal["accept", "reject"]


@router.post("/capture/review")
def review(items: list[Review], s: SessionDep, actor: ActorDep) -> Any:
    admin(actor)
    accepted = [x.rule for x in items if x.decision == "accept"]
    version = None
    if accepted:
        body = guard(capture.payload, s, accepted)
        version = guard(knowledge.create_draft, s, "rules", actor.user, actor.role, body, "Specialist transcript").version
    audit.log(s, actor.user, actor.role, "capture_review", "rules", str(version), after={"prompt": capture.PROMPT, "items": [i.model_dump() for i in items]})
    return {"version": version}


@router.post("/contact", status_code=201)
def contact(request: Request, s: SessionDep, text: str = Body(embed=True, min_length=10, max_length=12000)) -> Any:
    limit(request)  # public form: same per-visitor limit as the AI endpoints
    if len(text.strip()) < 10:
        raise ValueError("Please describe the job.")
    entry = Enquiry(source="form", text=text)
    s.add(entry)
    s.flush()
    audit.log(s, "customer", "customer", "form_received", "enquiry", str(entry.id))
    return {"received": True}


@router.get("/enquiries")
def inbox(s: SessionDep) -> Any:
    rows = s.scalars(select(Enquiry).where(Enquiry.quote_id.is_(None)).order_by(Enquiry.id.desc()))
    return [{"id": r.id, "source": r.source, "text": r.text, "received": r.created_at} for r in rows]


@router.get("/requests/new")
def new_requests(s: SessionDep, actor: ActorDep) -> Any:
    return requests.new_requests(s)


@router.post("/requests/{enquiry_id}/reviewed")
def request_reviewed(enquiry_id: int, s: SessionDep, actor: ActorDep) -> Any:
    try:
        e = requests.mark_reviewed(s, enquiry_id, actor.user, actor.role)
    except requests.RequestError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"id": e.id, "reviewed_at": e.reviewed_at, "reviewed_by": e.reviewed_by, "remaining": requests.new_requests(s, limit=0)["count"]}


@router.get("/sample-call")
def sample_call() -> FileResponse:
    return FileResponse(SEED_DIR / "synthetic-call.wav", media_type="audio/wav", filename="synthetic-call.wav")


@router.get("/quotes/{qid}/actuals")
def job_data(qid: int, s: SessionDep) -> Any:
    q = guard(quotes.get_quote, s, qid)
    if q.status != "accepted":
        raise ValueError("Only accepted jobs can have actuals.")
    job = s.get(JobActual, qid)
    return {
        "values": job.values_json if job else None,
        "estimate": actuals.estimates(q, float(knowledge.rates_at(s, q.rates_version).rate("fabric_wastage").value)),
    }


@router.put("/quotes/{qid}/actuals")
def record(qid: int, data: actuals.Actual, s: SessionDep, actor: ActorDep) -> Any:
    old = job_data(qid, s)["values"]
    values = data.model_dump(mode="json")
    s.merge(JobActual(quote_id=qid, values_json=values))
    audit.log(s, actor.user, actor.role, "actuals_saved", "quote", guard(quotes.get_quote, s, qid).number, old, values)
    return values


@router.get("/actuals")
def comparison(s: SessionDep) -> Any:
    return actuals.report(s)


@router.post("/actuals/draft")
def draft_actual(s: SessionDep, actor: ActorDep, selection: dict[str, Any]) -> Any:
    admin(actor)
    return {"version": guard(actuals.draft, s, selection, actor.user, actor.role)}


@router.post("/alternatives")
def fixes(spec: QuoteSpec, s: SessionDep, cheapest: bool = False) -> Any:
    return alternatives.search(spec, knowledge.live_rules(s), knowledge.live_rates(s), date.today(), cheapest)


@router.post("/chat")
def conversation(turn: chat.Turn, s: SessionDep, request: Request) -> Any:
    state = request.app.state
    llm = getattr(state, "chat_llm", None) or state.llm
    if llm and turn.message.strip():
        ok, _ = state.chat_limiter.check(request.client.host if request.client else "local")
        if not ok:
            llm = None  # over the limit: the guided, scripted chat still works
    return chat.respond(s, turn, llm)
