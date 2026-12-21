"""Chase's tables. Everything a case needs to survive a crash lives here or in the checkpointer.

Naming: a *case* is one long-lived dispute (one LangGraph thread, thread_id = case id).
"""

import secrets
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .constants import (
    ApprovalStatus,
    CaseStatus,
    InboxStatus,
    InputSource,
    OutboxStatus,
    TimerKind,
    TimerStatus,
)
from .db import Base, utc_now


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(4)}"


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("case"))
    owner_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    # Which playbook, prompt and tools the case uses. Never which worker runs it.
    agent_type: Mapped[str] = mapped_column(String(64), default="medical_bill")
    # open · waiting · won · lost · closed · needs_attention
    status: Mapped[str] = mapped_column(String(32), default=CaseStatus.OPEN)
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)

    # The lease: which worker may run this case right now, until when, and the fencing token.
    lease_owner: Mapped[str | None] = mapped_column(String(64), default=None)
    lease_expires_at: Mapped[datetime | None] = mapped_column(default=None)
    lease_version: Mapped[int] = mapped_column(default=0)


class InboxItem(Base):
    """Every input to a case, from any interface or from a timer, in arrival order."""

    __tablename__ = "case_inbox"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    # message · email_received · timer_fired · approval_decision
    kind: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # web · cli · email · scheduler · api
    source: Mapped[str] = mapped_column(String(32), default=InputSource.API)
    # pending · done · dead
    status: Mapped[str] = mapped_column(String(16), default=InboxStatus.PENDING)
    attempts: Mapped[int] = mapped_column(default=0)
    # After a failed attempt, don't retry before this (exponential backoff).
    not_before: Mapped[datetime | None] = mapped_column(default=None)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    processed_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (Index("ix_case_inbox_pending", "case_id", "status", "id"),)


class Event(Base):
    """The append-only event log. SSE streams it; `seq` is the SSE event id."""

    __tablename__ = "event_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    seq: Mapped[int]
    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Same key for the same case → the same event, however often a step replays.
    # NULL means "never dedupe" (unique constraints allow many NULLs).
    dedupe_key: Mapped[str | None] = mapped_column(String(128), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    __table_args__ = (
        UniqueConstraint("case_id", "seq", name="uq_event_log_case_seq"),
        UniqueConstraint("case_id", "dedupe_key", name="uq_event_log_case_dedupe_key"),
    )


class Timer(Base):
    __tablename__ = "timers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32), default=TimerKind.FOLLOW_UP)
    due_at: Mapped[datetime] = mapped_column(index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # scheduled · fired · cancelled
    status: Mapped[str] = mapped_column(String(16), default=TimerStatus.SCHEDULED)
    # Same key, same timer, however many times the step replays.
    idempotency_key: Mapped[str | None] = mapped_column(String(128), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    fired_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_timers_idempotency_key"),)


class Approval(Base):
    """A run parked on a human decision. One row per LangGraph interrupt."""

    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("apr"))
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    interrupt_id: Mapped[str] = mapped_column(String(64), unique=True)
    # The HITL request: [{"name": ..., "args": ..., "description": ...}, ...]
    action_requests: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # pending · approved · rejected
    status: Mapped[str] = mapped_column(String(16), default=ApprovalStatus.PENDING)
    decision: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    decided_via: Mapped[str | None] = mapped_column(String(32), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    decided_at: Mapped[datetime | None] = mapped_column(default=None)


class OutboxMessage(Base):
    """An email the agent wants sent. Only the outbox relay ever sends it."""

    __tablename__ = "outbox"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    # hash(case_id, tool_call_id): the same tool call always produces the same key.
    idempotency_key: Mapped[str] = mapped_column(String(128))
    to_address: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    # pending · sent · failed
    status: Mapped[str] = mapped_column(String(16), default=OutboxStatus.PENDING)
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    sent_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_outbox_idempotency_key"),)
