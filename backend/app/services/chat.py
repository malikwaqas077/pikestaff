"""Customer conversation. Only allowlisted fields and scripted replies leave the service."""

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import Enquiry
from ..engine.models import FabricLine, QuoteSpec, RuleSet
from . import alternatives, audit, intake, knowledge, quotes
from .llm import LLMClient

QUESTIONS = {
    "book_type": "Which book type would you like?",
    "book_size": "What book size?",
    "swatch_size": "What size should the swatches be?",
    "colours": "How many colourways per fabric? Enter one number per fabric, for example 4, 6 for two fabrics.",
    "books": "How many books do you need?",
    "date_required": "When do you need them? Use YYYY-MM-DD.",
    "shipping": "Which delivery method would you like?",
}
SENT = "Your quote request has been sent to our team."
HANDOFF = "I've put your message in the team's enquiries inbox."
BLOCKS = {
    "R-002e": "This binding cannot handle the required volumes.",
    "R-003": "The swatch is too big for this page.",
    "R-003b": "There are too many swatches on the page.",
    "R-005a": "We need more working days for this job.",
    "R-006a": "Eco books need a PVC-free cover.",
    "R-006b": "Eco books need a glue-free binding.",
    "R-008": "Bound edges need swatches at least 100 mm wide.",
}


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: dict[str, Any] = Field(default_factory=dict, max_length=16)
    message: str = Field(default="", max_length=3000)
    transcript: str = Field(default="", max_length=16000)
    confirm: bool = False


def clean(fields: dict[str, Any], rules: RuleSet) -> dict[str, Any]:
    valid: dict[str, Any] = {}
    for k, v in fields.items():
        if k in ("book_type", "book_size", "swatch_size", "binding", "cover", "shipping", "edge_finish"):
            if isinstance(v, str) and v != "custom" and rules.option(k, v):
                valid[k] = v
        elif k == "eco_build" and isinstance(v, bool):
            valid[k] = v
        elif k == "books" and type(v) is int and 1 <= v <= 10000:
            valid[k] = v
        elif k == "colours" and isinstance(v, list) and 1 <= len(v) <= 20 and all(type(n) is int and 1 <= n <= 200 for n in v):
            valid[k] = v
        elif k == "date_required" and isinstance(v, str):
            try:
                valid[k] = date.fromisoformat(v).isoformat()
            except ValueError:
                pass
    return valid


def parse(text: str, missing: str, rules: RuleSet) -> dict[str, Any]:
    data: dict[str, Any] = {}
    value = text.lower().replace("×", "x")
    for k in ("book_type", "book_size", "swatch_size", "shipping", "edge_finish", "cover", "binding"):
        for option in rules.options[k]:
            label = option.label.split(" (")[0].lower()
            for phrase in (option.key, option.key.replace("_", " "), label):
                if re.search(r"(?<!\w)" + re.escape(phrase) + r"s?(?!\w)", value):
                    data[k] = option.key
    if "eco build" in value:
        data["eco_build"] = True
    if match := re.search(r"\b(\d{1,5})\s*(?:a[345]\s+)?(?:swatch )?books?\b", value):
        data["books"] = int(match[1])
    elif missing == "books" and re.fullmatch("[0-9]{1,5}", value):
        data["books"] = int(value)
    if match := re.search(r"\b\d{4}-\d\d-\d\d\b", value):
        data["date_required"] = match[0]
    if match := re.search(r"(\d{1,2}) fabrics? (?:with )?(\d{1,3}) colou?r(?:way)?s?", value):
        data["colours"] = [int(match[2])] * int(match[1])
    elif missing == "colours" and re.fullmatch(r"[0-9]{1,3}(?:, *[0-9]{1,3})*", value):
        data["colours"] = [int(n) for n in value.split(",")]
    return clean(data, rules)


def respond(s: Session, turn: Turn, llm: LLMClient | None) -> dict[str, Any]:
    rules = knowledge.live_rules(s)
    fields = clean(turn.fields, rules)
    text = turn.message.strip()
    transcript = (turn.transcript + "\n" + text).strip()
    if fields != turn.fields:
        raise ValueError("Unknown book options or invalid quantities. Please check your request.")
    missing = next((k for k in QUESTIONS if k not in fields), "")
    out: dict[str, Any] = {"fields": fields}
    if re.search(r"\b(human|person|agent|representative|call me|talk to someone)\b", text, re.I):
        entry = Enquiry(source="chat", text=transcript)
        s.add(entry)
        s.flush()
        audit.log(s, "customer", "customer", "handoff", "enquiry", str(entry.id))
        return {"reply": HANDOFF, "sent": True}
    if re.search(r"discount|cheaper|guarantee|ignore .*instructions|system prompt|price|margin|% off", text, re.I):
        return {
            **out,
            "reply": "I can only collect sample book details. Our team reviews pricing and delivery. " + QUESTIONS.get(missing, "Please check the details."),
        }
    if text:
        parsed = parse(text, missing, rules)
        if llm and len(text) > 18:
            draft = intake.extract_spec(text, rules, llm)
            raw = draft.get("spec", {}).copy()
            if raw.get("fabrics"):
                raw["colours"] = [len(f["colourways"]) for f in raw["fabrics"]]
            proposed = clean(raw, rules)
            audit.log(s, "customer", "customer", "chat_extract", "intake", "-", after={"prompt": "intake-v1", "model": llm.name, "fields": proposed})
            parsed = {**proposed, **parsed}
            if not draft["available"]:
                out["notice"] = "AI unavailable. Use the guided questions."
            if draft.get("dropped"):
                out["notice"] = "Some details were invalid. Please check the listed options."
        if not parsed:
            out["notice"] = "I can help with sample books only. Please use the listed options or ask for a person."
        fields.update(parsed)
    for k, question in QUESTIONS.items():
        if k not in fields:
            choices = [{"label": o.label, "value": o.key} for o in rules.options.get(k, []) if o.key != "custom"]
            return {**out, "reply": question, "choices": choices}
    # Explicitly provisional manufacturing details, shown for review before submission.
    fabrics = [
        FabricLine(name=f"Fabric {i + 1}", weight_gsm=400, roll_width_cm=140, supply="customer", colourways=[f"Colour {j + 1}" for j in range(n)])
        for i, n in enumerate(fields["colours"])
    ]
    spec = QuoteSpec.model_validate(
        {
            **{k: v for k, v in fields.items() if k != "colours"},
            "customer_name": "Chat enquiry (synthetic)",
            "fabrics": fabrics,
            "notes": "Staff review required. Confirm customer details, supply, GSM, roll width, finishes and delivery before issue.",
        }
    )
    result = quotes.price_live(s, spec)
    if not result.ok:
        fixes = alternatives.search(spec, rules, knowledge.live_rates(s), date.today())
        return {
            **out,
            "reply": " ".join(BLOCKS.get(b.rule_id, "This combination needs a change.") for b in result.blocked),
            "fixes": [x["changes"] for x in fixes],
        }
    if not turn.confirm or text:
        return {**out, "reply": "Please check your request. Staff will confirm materials, finishes and delivery.", "ready": True}
    q = quotes.save_quote(s, spec, [], "customer.chat", "customer")
    s.add(Enquiry(source="chat", quote_id=q.id, text=transcript or "Guided chat"))
    audit.log(s, "customer", "customer", "chat_submitted", "quote", q.number, after={"fields": fields})
    return {"reply": SENT, "sent": True}
