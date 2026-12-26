"""Recoup's tables. Everything a case needs to survive a crash lives here or in the checkpointer.

Naming: a *case* is one long-lived dispute (one LangGraph thread, thread_id = case id).
"""

import secrets
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .constants import (
    AgentMode,
    ApprovalStatus,
    CaseStatus,
    CaseType,
    FactSource,
    FindingStatus,
    InboxStatus,
    InputSource,
    OutboxStatus,
    TimerKind,
    TimerStatus,
)
from .db import Base, utc_now


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(4)}"


class User(Base):
    """A person who has signed in."""

    __tablename__ = "users"

    # The id WorkOS gave them.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Workspace(Base):
    """What cases belong to. Everyone has their own (see people.py); companies come later."""

    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"

    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)


class ConnectedEmail(Base):
    """An email account someone connected (see email_accounts.py). Composio has the sign-in."""

    __tablename__ = "connected_emails"

    # Composio's.
    account_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    connector: Mapped[str] = mapped_column(String(32))
    address: Mapped[str] = mapped_column(String(320))
    # New emails go out from here. Without one, from the oldest.
    is_default: Mapped[bool] = mapped_column(default=False)
    connected_at: Mapped[datetime] = mapped_column(default=utc_now)


class EditedPlaybook(Base):
    """A playbook a workspace rewrote. Without a row, they use ours (see playbooks.py)."""

    __tablename__ = "edited_playbooks"

    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    case_type: Mapped[str] = mapped_column(String(64), primary_key=True)
    instructions: Mapped[str] = mapped_column(Text)
    # Which text of ours they last saw, to tell them when ours has changed.
    default_version: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(default=utc_now)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("case"))
    # Who can see it.
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    # Whose connected accounts the agent uses: a user today, a workspace once companies have their
    # own. Two tables, so no foreign key.
    owner_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    # A CaseType: which playbook the case uses. Never which worker runs it.
    agent_type: Mapped[str] = mapped_column(String(64), default=CaseType.UNSORTED)
    # open · waiting · won · lost · closed · needs_attention
    status: Mapped[str] = mapped_column(String(32), default=CaseStatus.OPEN)
    summary: Mapped[str] = mapped_column(Text, default="")
    # The money the user wants back. Empty until the agent knows it.
    amount_cents: Mapped[int | None] = mapped_column(default=None)
    # An AgentMode: what the agent may do without asking.
    mode: Mapped[str] = mapped_column(String(16), default=AgentMode.AUTO, server_default=AgentMode.AUTO)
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
    # message · email_received · timer_fired · approval_decision · step_finished
    kind: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # web · cli · email · scheduler · api
    source: Mapped[str] = mapped_column(String(32), default=InputSource.API)
    # Who wrote it. Empty for timers and incoming email.
    author_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), default=None)
    # pending · held · done · dead
    status: Mapped[str] = mapped_column(String(16), default=InboxStatus.PENDING)
    attempts: Mapped[int] = mapped_column(default=0)
    # After a failed attempt, don't retry before this (exponential backoff).
    not_before: Mapped[datetime | None] = mapped_column(default=None)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    processed_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        Index("ix_case_inbox_pending", "case_id", "status", "id"),
        Index("ix_case_inbox_author", "author_id", "created_at"),
    )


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


class LiveReply(Base):
    """The reply a case's agent is writing right now. Temporary: see live_reply.py."""

    __tablename__ = "live_replies"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(128))
    text: Mapped[str] = mapped_column(Text)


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
    # pending · approved · rejected · replaced
    status: Mapped[str] = mapped_column(String(16), default=ApprovalStatus.PENDING)
    decision: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    decided_via: Mapped[str | None] = mapped_column(String(32), default=None)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    decided_at: Mapped[datetime | None] = mapped_column(default=None)
    # The user's mailbox an email goes out from. They can pick another one when they approve it.
    from_address: Mapped[str | None] = mapped_column(String(320), default=None)


class OutboxMessage(Base):
    """An email the agent wants sent. Only the outbox relay ever sends it."""

    __tablename__ = "outbox"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    # hash(case_id, tool_call_id): the same tool call always produces the same key.
    idempotency_key: Mapped[str] = mapped_column(String(128))
    # The user's mailbox it goes out from. None on emails from before people could have several: their default.
    from_address: Mapped[str | None] = mapped_column(String(320), default=None)
    to_address: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    # pending · sending · sent · failed
    status: Mapped[str] = mapped_column(String(16), default=OutboxStatus.PENDING)
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    # When sending started, until it's sent. That's how a relay that died mid-send is noticed.
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    # The conversation it started, and when that was last checked for replies (see email_replies.py).
    thread_id: Mapped[str | None] = mapped_column(String(128), default=None)
    replies_checked_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_outbox_idempotency_key"),)


class ReceivedEmail(Base):
    """An email that was put in a case's inbox, so the next look at the mailbox doesn't add it again."""

    __tablename__ = "received_emails"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    received_at: Mapped[datetime] = mapped_column(default=utc_now)


class Finding(Base):
    """A charge the email scan thinks is worth a look. Nothing happens until the user says yes."""

    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("find"))
    # Whose mailbox it came from. Like a case's owner_id.
    owner_id: Mapped[str] = mapped_column(String(64))
    # Lowercased. One card per merchant, so next month's renewal doesn't ask again.
    merchant_key: Mapped[str] = mapped_column(String(200))
    merchant: Mapped[str] = mapped_column(String(200))
    case_type: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text)
    # The email it came from, and the user's mailbox that's in.
    mailbox: Mapped[str | None] = mapped_column(String(320), default=None)
    message_id: Mapped[str] = mapped_column(String(128))
    thread_id: Mapped[str] = mapped_column(String(128))
    received_at: Mapped[str] = mapped_column(String(64))
    # new · opened · dismissed
    status: Mapped[str] = mapped_column(String(16), default=FindingStatus.NEW)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    __table_args__ = (UniqueConstraint("owner_id", "merchant_key", name="uq_findings_owner_merchant"),)


class RememberedFact(Base):
    """Something about the user that every case should know (see memory.py)."""

    __tablename__ = "remembered_facts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("fact"))
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    text: Mapped[str] = mapped_column(String(200))
    # Whether it can stop being true, like an insurer or an address. Then it needs confirming again.
    can_change: Mapped[bool]
    # settings · said_in_case · outside
    source: Mapped[str] = mapped_column(String(16), default=FactSource.SETTINGS)
    # The case it came up in, and the user's own words there.
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id"), default=None)
    quote: Mapped[str | None] = mapped_column(Text, default=None)
    # The fact this one takes the place of.
    replaces_id: Mapped[str | None] = mapped_column(ForeignKey("remembered_facts.id", ondelete="SET NULL"), default=None)
    # When the user last said it's true. Until they have, no agent sees it.
    confirmed_at: Mapped[datetime | None] = mapped_column(default=None)
    # When another fact took its place.
    ended_at: Mapped[datetime | None] = mapped_column(default=None)
    # Same key, same fact, however many times the step replays.
    idempotency_key: Mapped[str | None] = mapped_column(String(128), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_remembered_facts_idempotency_key"),)


class UploadedFile(Base):
    """A bill, letter or photo the user attached. Messages refer to it by id (see files.py)."""

    __tablename__ = "files"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: f"file_{secrets.token_hex(16)}")
    owner_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    media_type: Mapped[str] = mapped_column(String(32))
    size_bytes: Mapped[int]
    # Deferred: listing files never loads megabytes by accident.
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    # When a message with this file was sent. Files that never were get cleaned up.
    attached_at: Mapped[datetime | None] = mapped_column(default=None)


class Spending(Base):
    """One thing that cost money: a model call or a browser (see spending.py)."""

    __tablename__ = "spending"
    __table_args__ = (Index("ix_spending_user_created", "user_id", "created_at"), Index("ix_spending_created_at", "created_at"))

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Whose allowance it comes out of: the case's owner.
    user_id: Mapped[str] = mapped_column(String(64))
    # Empty for the email scan, which belongs to no case.
    case_id: Mapped[str | None] = mapped_column(String(32), default=None)
    # A SpendingKind.
    kind: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(100), default="")
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    # Millionths of a dollar.
    cost_micros: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Deletion(Base):
    """That something was deleted, and nothing about what was in it (see deletion.py)."""

    __tablename__ = "deletions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # A DeletionKind.
    kind: Mapped[str] = mapped_column(String(16))
    # The id of the case or the person. Nothing else has these ids any more.
    subject_id: Mapped[str] = mapped_column(String(64))
    requested_by: Mapped[str] = mapped_column(String(64))
    requested_at: Mapped[datetime] = mapped_column(default=utc_now)
    not_before: Mapped[datetime]
    # When the last of it was gone, also outside our own tables.
    finished_at: Mapped[datetime | None] = mapped_column(default=None)


class Feedback(Base):
    """What someone thought of one message from the agent (see feedback.py)."""

    __tablename__ = "feedback"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("fb"))
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    # The message: an `agent.message` event of the case.
    event_seq: Mapped[int]
    # up · down
    rating: Mapped[str] = mapped_column(String(8))
    note: Mapped[str] = mapped_column(Text, default="")
    # The case up to that message, if they chose to share it.
    shared_events: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON(none_as_null=True), default=None)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now)
    # When whoever runs Recoup was told in Slack.
    told_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (UniqueConstraint("case_id", "event_seq", "user_id", name="uq_feedback_message_user"),)


class SlackLink(Base):
    """Someone who uses Recoup from Slack too (see slack/)."""

    __tablename__ = "slack_links"

    # No foreign key: when someone deletes their account, this goes after they do (see deletion.py).
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    team_id: Mapped[str] = mapped_column(String(32))
    slack_user_id: Mapped[str] = mapped_column(String(32))
    # Their direct messages with Recoup.
    channel_id: Mapped[str] = mapped_column(String(32))
    # Encrypted. With it, anyone could write to them as Recoup.
    sealed_token: Mapped[str] = mapped_column(Text)
    linked_at: Mapped[datetime] = mapped_column(default=utc_now)

    __table_args__ = (UniqueConstraint("team_id", "slack_user_id", name="uq_slack_links_team_user"),)


class SlackThread(Base):
    """A case's thread in Slack, and how much of the case has been told there (see slack/relay.py)."""

    __tablename__ = "slack_threads"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), primary_key=True)
    # Slack's id of the thread's first message. Empty until there's something to say.
    thread_ts: Mapped[str | None] = mapped_column(String(32), default=None, index=True)
    # The last event that was looked at.
    posted_seq: Mapped[int] = mapped_column(default=0)
    # Which message asks for what, by approval or step id: {"ts": ..., "seq": ..., "has_title": ...}
    asked_in: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class SlackDelivery(Base):
    """An event from Slack that was handled. Slack sends one again when we answer slowly."""

    __tablename__ = "slack_deliveries"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    received_at: Mapped[datetime] = mapped_column(default=utc_now)
