"""Every status, kind and source in Chase, defined once.

They're StrEnums, so each member *is* its string value: it's stored in the database, sent
over the API and compared with plain strings unchanged. Renaming a value is a data change
(and the frontend mirrors these in web/lib/constants.ts), so treat the values as part of
the wire format and the member names as free to change.
"""

from enum import StrEnum


class CaseStatus(StrEnum):
    OPEN = "open"  # the agent is working on it
    WAITING = "waiting"  # waiting on someone else (the provider, the insurer)
    WON = "won"
    LOST = "lost"
    CLOSED = "closed"
    NEEDS_ATTENTION = "needs_attention"  # something failed and a human should look


class InputKind(StrEnum):
    MESSAGE = "message"
    EMAIL_RECEIVED = "email_received"
    TIMER_FIRED = "timer_fired"
    APPROVAL_DECISION = "approval_decision"


class InputSource(StrEnum):
    API = "api"
    WEB = "web"
    CLI = "cli"
    EMAIL = "email"
    SCHEDULER = "scheduler"
    TEST = "test"


class InboxStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    DEAD = "dead"


class TimerKind(StrEnum):
    FOLLOW_UP = "follow_up"


class TimerStatus(StrEnum):
    SCHEDULED = "scheduled"
    FIRED = "fired"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Decision(StrEnum):
    """What a human can answer to an approval. Also the HITL middleware's decision types."""

    APPROVE = "approve"
    REJECT = "reject"


DECISION_TO_APPROVAL_STATUS = {
    Decision.APPROVE: ApprovalStatus.APPROVED,
    Decision.REJECT: ApprovalStatus.REJECTED,
}


class OutboxStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class EventKind(StrEnum):
    CASE_CREATED = "case.created"
    CASE_STATUS_CHANGED = "case.status_changed"
    INPUT_RECEIVED = "input.received"
    INPUT_DEAD_LETTERED = "input.dead_lettered"
    RUN_STARTED = "run.started"
    RUN_PARKED = "run.parked"
    RUN_FINISHED = "run.finished"
    RUN_FAILED = "run.failed"
    AGENT_MESSAGE = "agent.message"
    TOOL_CALLED = "tool.called"
    TOOL_RESULT = "tool.result"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_DECIDED = "approval.decided"
    EMAIL_QUEUED = "email.queued"
    EMAIL_SENT = "email.sent"
    EMAIL_SEND_FAILED = "email.send_failed"
    TIMER_SCHEDULED = "timer.scheduled"
