"""Thin wrapper around the Anthropic Claude API, so the rest of the app (and the
tests) only see a small interface. The AI never produces or changes a price.

The model is set by PIKE_LLM_MODEL. The key comes only from the environment
(ANTHROPIC_API_KEY); it never reaches the browser.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from datetime import date
from typing import Any, Protocol

log = logging.getLogger("pike.llm")

DEFAULT_MODEL = "claude-opus-5-5"


class LLMUnavailable(RuntimeError):
    """No key, network failure, refusal or bad output. Callers fall back to manual entry."""


class LLMClient(Protocol):
    name: str

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]: ...

    def complete_text(self, system: str, user: str, max_tokens: int = 400) -> str: ...


class AnthropicLLM:
    provider = "cloud"
    def __init__(self, model: str | None = None):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise LLMUnavailable("no ANTHROPIC_API_KEY set")
        import anthropic  # imported lazily so the app runs without the SDK configured

        self._anthropic = anthropic
        self.client = anthropic.Anthropic(timeout=60.0, max_retries=1)
        self.model = model or os.environ.get("PIKE_LLM_MODEL", DEFAULT_MODEL)
        self.name = f"Anthropic Claude ({self.model})"

    def _create(self, **kw: Any) -> Any:
        a = self._anthropic
        try:
            # Server-side refusal fallback (beta); fall back to a plain request if the account or SDK rejects it.
            return self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
        except (a.BadRequestError, TypeError, AttributeError):
            return self.client.messages.create(**kw)

    def _text(self, response: Any) -> str:
        if getattr(response, "stop_reason", None) == "refusal":
            raise LLMUnavailable("the model declined this request")
        if getattr(response, "stop_reason", None) == "max_tokens":
            raise LLMUnavailable("the model's answer was cut off")
        return "".join(b.text for b in response.content if getattr(b, "type", "") == "text")

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        a = self._anthropic
        try:
            resp = self._create(
                model=self.model,
                max_tokens=8000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            )
        except (a.APIConnectionError, a.APIStatusError) as exc:
            raise LLMUnavailable(f"AI service error: {exc.__class__.__name__}") from exc
        try:
            data = json.loads(self._text(resp))
        except json.JSONDecodeError as exc:
            raise LLMUnavailable("the AI returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise LLMUnavailable("the AI returned an unexpected shape")
        return data

    def complete_text(self, system: str, user: str, max_tokens: int = 400) -> str:
        a = self._anthropic
        try:
            resp = self._create(
                model=self.model,
                max_tokens=max(max_tokens, 2000),
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "low"},
            )
        except (a.APIConnectionError, a.APIStatusError) as exc:
            raise LLMUnavailable(f"AI service error: {exc.__class__.__name__}") from exc
        return self._text(resp).strip()


class ReplayLLM:
    """Canned answers for the sample enquiries (PIKE_LLM=replay). Used by the end-to-end
    tests and for offline demos; clearly labelled, never a real model."""

    provider = "replay"
    name = "replay (canned answers for the sample emails, not a live model)"

    def __init__(self) -> None:
        from app.seedload import SEED_DIR

        with open(SEED_DIR / "intake_replay.json", encoding="utf-8") as fh:
            self.answers: dict[str, dict[str, Any]] = json.load(fh)

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        for marker, payload in self.answers.items():
            if marker in user:
                return payload
        raise LLMUnavailable("replay mode only knows the sample enquiries")

    def complete_text(self, system: str, user: str, max_tokens: int = 400) -> str:
        return ""


def get_llm() -> LLMClient | None:
    if os.environ.get("PIKE_LLM") == "replay":
        return ReplayLLM()
    try:
        return AnthropicLLM()
    except LLMUnavailable:
        return None
    except Exception:  # SDK missing or misconfigured
        log.exception("could not start the LLM client")
        return None


def get_chat_llm(default: LLMClient | None) -> LLMClient | None:
    """A faster model for the customer chat (PIKE_CHAT_MODEL). Falls back to the main client."""
    if isinstance(default, AnthropicLLM):
        try:
            return AnthropicLLM(os.environ.get("PIKE_CHAT_MODEL", "claude-haiku-5-5"))
        except Exception:
            log.exception("could not start the chat LLM client")
    return default


class RateLimiter:
    """In-memory limits: N calls per key per hour, plus a daily cap for the whole demo."""

    def __init__(self, per_hour: int, per_day: int):
        self.per_hour = per_hour
        self.per_day = per_day
        self.calls: dict[str, deque[float]] = defaultdict(deque)
        self.day = date.today()
        self.day_count = 0
        self.lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, str]:
        now = time.time()
        with self.lock:
            if date.today() != self.day:
                self.day, self.day_count = date.today(), 0
            q = self.calls[key]
            while q and now - q[0] > 3600:
                q.popleft()
            if len(q) >= self.per_hour:
                return False, f"limit of {self.per_hour} AI extractions per hour reached; please fill the form by hand"
            if self.day_count >= self.per_day:
                return False, "the demo's daily AI allowance is used up; please fill the form by hand"
            q.append(now)
            self.day_count += 1
            return True, ""
