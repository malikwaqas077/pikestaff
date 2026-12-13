"""Append-only audit log (WF-04)."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import AuditEvent


def _jsonable(v: Any) -> Any:
    if v is None:
        return None
    return json.loads(json.dumps(v, default=lambda o: str(o) if isinstance(o, Decimal) else o.isoformat() if hasattr(o, "isoformat") else str(o)))


def log(
    s: Session,
    user: str,
    role: str,
    action: str,
    entity: str,
    entity_id: str,
    before: Any = None,
    after: Any = None,
    note: str = "",
) -> AuditEvent:
    if isinstance(after, dict) and "model" in after:
        model = str(after["model"]).lower()
        provider = "replay" if "replay" in model else "cloud" if "anthropic" in model or "whisper" in model else "local"
        after = {"provider": provider, "prompt": "none", "settings": {"temperature": 0} if provider == "local" else {"mode": provider}, **after}
    ev = AuditEvent(
        user=user, role=role, action=action, entity=entity, entity_id=entity_id, before=_jsonable(before), after=_jsonable(after), note=note
    )
    s.add(ev)
    s.flush()
    return ev


def list_events(s: Session, limit: int = 200, entity: str | None = None) -> list[AuditEvent]:
    q = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if entity:
        q = q.where(AuditEvent.entity == entity)
    return list(s.scalars(q))
