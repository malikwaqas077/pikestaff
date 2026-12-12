"""Knowledge store and quote store (SQLAlchemy 2).

SQLite for the demo and the executable; the same models run on PostgreSQL by
changing ``PIKE_DB_URL``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class KnowledgeVersion(Base):
    """One version of the rule set or the rate set. Live versions are never edited."""

    __tablename__ = "knowledge_version"
    __table_args__ = (UniqueConstraint("kind", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # rules | rates
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))  # draft | pending | live | retired | rejected
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    based_on: Mapped[int | None] = mapped_column(Integer, nullable=True)
    author: Mapped[str] = mapped_column(String(80))
    approver: Mapped[str | None] = mapped_column(String(80), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    effective_from: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Quote(Base):
    __tablename__ = "quote"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    # draft | awaiting_approval | approved | issued | rejected | accepted | lost
    status: Mapped[str] = mapped_column(String(20), default="draft")
    lost_reason: Mapped[str] = mapped_column(Text, default="")
    customer_name: Mapped[str] = mapped_column(String(160), index=True)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON)
    overrides: Mapped[list[Any]] = mapped_column(JSON, default=list)
    as_of: Mapped[date] = mapped_column(Date)
    rules_version: Mapped[int] = mapped_column(Integer)
    rates_version: Mapped[int] = mapped_column(Integer)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    total_pence: Mapped[int] = mapped_column(Integer, default=0, index=True)
    price_per_book_pence: Mapped[int] = mapped_column(Integer, default=0)
    books: Mapped[int] = mapped_column(Integer, default=0)
    book_type: Mapped[str] = mapped_column(String(30), default="")
    distinct_swatches: Mapped[int] = mapped_column(Integer, default=0)
    golden: Mapped[bool] = mapped_column(Boolean, default=False)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    flag_reviews: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Manager sign-off for flagged quotes: state, reasons, who asked, who decided, and the
    # fingerprint of the exact spec and price that was approved (an edit voids the approval).
    approval: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(80), default="designer")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class OverrideRecord(Base):
    """Every override, with the spec attributes needed to mine patterns later (OVR-03, AI-03)."""

    __tablename__ = "override_record"

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quote.id"), index=True)
    target: Mapped[str] = mapped_column(String(60))
    original_pence: Mapped[int] = mapped_column(Integer)
    new_pence: Mapped[int] = mapped_column(Integer)
    pct_change: Mapped[float] = mapped_column()  # stored for querying only; never used in pricing
    reason_category: Mapped[str] = mapped_column(String(40), index=True)
    reason: Mapped[str] = mapped_column(Text)
    user: Mapped[str] = mapped_column(String(80))
    attrs: Mapped[dict[str, Any]] = mapped_column(JSON)  # cover, binding, eco_build, edge_finish, swatch_band, customer
    rule_ids: Mapped[list[Any]] = mapped_column(JSON, default=list)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class AuditEvent(Base):
    """Append-only log of changes, approvals and overrides (WF-04)."""

    __tablename__ = "audit_event"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    user: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(60))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")


class RuleSuggestion(Base):
    __tablename__ = "rule_suggestion"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(120), unique=True)
    attribute: Mapped[str] = mapped_column(String(40))
    value: Mapped[str] = mapped_column(String(60))
    matching: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    median_pct: Mapped[float] = mapped_column()
    proposed_rule: Mapped[dict[str, Any]] = mapped_column(JSON)
    explanation: Mapped[str] = mapped_column(Text)
    explanation_by: Mapped[str] = mapped_column(String(40), default="template")
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | dismissed | drafted
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


@event.listens_for(AuditEvent, "before_update")
def _audit_is_append_only(*_: Any) -> None:
    raise RuntimeError("the audit log is append-only")


@event.listens_for(AuditEvent, "before_delete")
def _audit_no_delete(*_: Any) -> None:
    raise RuntimeError("the audit log is append-only")


class Database:
    def __init__(self, url: str):
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(url, connect_args=connect_args, future=True)
        if url.startswith("sqlite"):

            @event.listens_for(self.engine, "connect")
            def _pragma(dbapi_conn: Any, _: Any) -> None:
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA foreign_keys=ON")
                cur.execute("PRAGMA journal_mode=WAL")
                cur.close()

        self.Session = sessionmaker(self.engine, expire_on_commit=False, future=True)

    def create_all(self) -> None:
        # Older desktop demos were created without Alembic. SQLite does
        # not enforce VARCHAR lengths, so only new columns are needed.
        schema = inspect(self.engine)
        if self.engine.dialect.name == "sqlite" and schema.has_table("quote") and not schema.has_table("alembic_version"):
            if not any(c["name"] == "approval" for c in schema.get_columns("quote")):
                with self.engine.begin() as conn:
                    conn.exec_driver_sql("ALTER TABLE quote ADD COLUMN approval JSON NOT NULL DEFAULT '{}'")
            if schema.has_table("enquiry") and not any(c["name"] == "reviewed_at" for c in schema.get_columns("enquiry")):
                with self.engine.begin() as conn:
                    conn.exec_driver_sql("ALTER TABLE enquiry ADD COLUMN reviewed_at DATETIME")
                    conn.exec_driver_sql("ALTER TABLE enquiry ADD COLUMN reviewed_by VARCHAR(80) NOT NULL DEFAULT ''")
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        s = self.Session()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()


class Enquiry(Base):
    __tablename__ = "enquiry"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    quote_id: Mapped[int | None] = mapped_column(ForeignKey("quote.id"), unique=True)
    # Website requests (chat, contact form) stay "new" until a member of staff reviews them.
    reviewed_at: Mapped[datetime | None] = mapped_column(default=None)
    reviewed_by: Mapped[str] = mapped_column(String(80), default="", server_default="")


class JobActual(Base):
    __tablename__ = "job_actual"
    quote_id: Mapped[int] = mapped_column(ForeignKey("quote.id"), primary_key=True)
    values_json: Mapped[dict[str, Any]] = mapped_column(JSON)
