"""One text-client protocol. Only a server-configured address can receive local prompts."""

import os
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, StrictBool, TypeAdapter
from sqlalchemy import select

from ..db import AuditEvent
from .llm import AnthropicLLM, LLMClient, LLMUnavailable, ReplayLLM

Mode = Literal["replay", "cloud", "local"]


class Response(BaseModel):
    response: str


class ConnectionCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: StrictBool


class Ollama:
    provider = "local"

    def __init__(self) -> None:
        self.url = os.getenv("PIKE_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.name = os.getenv("PIKE_OLLAMA_MODEL", "qwen2.5:7b-instruct")

    def generate(self, system: str, user: str, limit: int, schema: dict[str, Any] | None = None) -> str:
        body: dict[str, Any] = {"model": self.name, "system": system, "prompt": user, "stream": False, "options": {"temperature": 0, "num_predict": limit}}
        if schema is not None:
            body["format"] = schema
        try:
            r = httpx.post(self.url + "/api/generate", json=body, timeout=httpx.Timeout(60, connect=2), trust_env=False)
            r.raise_for_status()
            return Response.model_validate(r.json()).response
        except (ValueError, httpx.HTTPError) as exc:
            raise LLMUnavailable("Ollama unavailable. Check the server and installed Qwen model.") from exc

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        try:
            return TypeAdapter(dict[str, Any]).validate_json(self.generate(system, user, 4096, schema))
        except ValueError as exc:
            raise LLMUnavailable("Invalid JSON from Ollama") from exc

    def complete_text(self, system: str, user: str, max_tokens: int = 400) -> str:
        return self.generate(system, user, max_tokens)


def select_client(mode: Mode) -> LLMClient:
    if mode == "local":
        return Ollama()
    if mode == "cloud":
        return AnthropicLLM()
    return ReplayLLM()


def probe(mode: Mode) -> tuple[LLMClient, str, float]:
    start = time.monotonic()
    try:
        client = select_client(mode)
        if mode != "replay":
            raw = client.complete_json(
                "Answer the connection test with ok true.",
                "Connection test",
                {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False},
            )
            if not ConnectionCheck.model_validate(raw).ok:
                raise LLMUnavailable("Invalid connection test response")
        return client, "Connected", round(1000 * (time.monotonic() - start), 1)
    except (LLMUnavailable, ValueError, ImportError) as exc:
        return ReplayLLM(), f"{exc} Using offline replay.", round(1000 * (time.monotonic() - start), 1)


def restore(state: Any, s: Any) -> None:
    event = s.scalar(select(AuditEvent).where(AuditEvent.action == "provider_selected").order_by(AuditEvent.id.desc()))
    mode = TypeAdapter(Mode).validate_python(event.after["selected"] if event else "replay")
    state.selected = mode
    state.llm, state.notice, _ = probe(mode)
    state.chat_llm = None
