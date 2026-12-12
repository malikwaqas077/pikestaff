"""New requests from the website: chat submissions and contact-form or "talk to a person" messages.

A request counts as new until a member of staff marks it reviewed. A chat request also stops
counting once its draft quote moves on (sent for approval, issued and so on), because someone
is clearly working on it."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import Enquiry, Quote
from . import audit

WEB_SOURCES = ("chat", "form")
CHAT_USER = "customer.chat"


class RequestError(ValueError):
    pass


def _new_query() -> Any:
    return (
        select(Enquiry, Quote)
        .outerjoin(Quote, Quote.id == Enquiry.quote_id)
        .where(Enquiry.source.in_(WEB_SOURCES), Enquiry.reviewed_at.is_(None))
        .where(or_(Enquiry.quote_id.is_(None), (Quote.created_by == CHAT_USER) & (Quote.status == "draft")))
        .order_by(Enquiry.created_at.desc(), Enquiry.id.desc())
    )


def new_requests(s: Session, limit: int = 50) -> dict[str, Any]:
    rows = s.execute(_new_query()).all()
    items = []
    for e, q in rows[:limit]:
        if q is not None:
            kind, title = "quote", f"{q.books} × {q.book_type.replace('_', ' ')}"
        elif e.source == "chat":
            kind, title = "message", "Asked to talk to a person"
        else:
            kind, title = "message", "Contact form enquiry"
        items.append(
            {
                "id": e.id,
                "source": e.source,
                "kind": kind,
                "title": title,
                "customer": q.customer_name if q is not None else "",
                "quote_id": q.id if q is not None else None,
                "quote_number": q.number if q is not None else None,
                "received": e.created_at.isoformat(),
                "preview": e.text.strip().splitlines()[-1][:140] if e.text.strip() else "",
            }
        )
    return {"count": len(rows), "items": items}


def mark_reviewed(s: Session, enquiry_id: int, user: str, role: str) -> Enquiry:
    e = s.get(Enquiry, enquiry_id)
    if e is None or e.source not in WEB_SOURCES:
        raise RequestError("No such website request")
    if e.reviewed_at is None:
        e.reviewed_at = datetime.now(UTC).replace(tzinfo=None)
        e.reviewed_by = user
        audit.log(s, user, role, "request_reviewed", "enquiry", str(e.id), after={"source": e.source, "quote_id": e.quote_id})
    return e


def web_quote_ids(s: Session, ids: list[int]) -> dict[int, str]:
    """Which of these quotes came from the website, and through which channel."""
    if not ids:
        return {}
    rows = s.execute(select(Enquiry.quote_id, Enquiry.source).where(Enquiry.quote_id.in_(ids), Enquiry.source.in_(WEB_SOURCES)))
    return {qid: src for qid, src in rows if qid is not None}
