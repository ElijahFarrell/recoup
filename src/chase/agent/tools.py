"""The case agent's own tools.

Who and which case come from the runtime context, which the worker sets and the model can't
see or change. Tools that touch the world never act directly: send_email writes an outbox
row, schedule_follow_up writes a timer row. Both derive an idempotency key from the tool
call id, so a replayed step finds its own earlier write.

Composio tools (read-only: search the inbox, read a thread) get added here later.
"""

import json
from dataclasses import dataclass
from datetime import timedelta

from langchain.tools import ToolRuntime, tool
from sqlalchemy import select

from ..cases import set_case_status
from ..constants import ApprovalStatus, CaseStatus, TimerKind, TimerStatus
from ..db import Database, utc_now
from ..leases import Claim, assert_lease_held
from ..models import Approval, Case, OutboxMessage, Timer
from ..outbox import idempotency_key_for, queue_email
from ..timers import schedule_timer


@dataclass
class ChaseContext:
    """Set by the worker for each run."""

    case_id: str
    database: Database
    claim: Claim | None = None


def _tool_call_id(runtime: ToolRuntime[ChaseContext]) -> str:
    if not runtime.tool_call_id:
        raise RuntimeError("tool called outside a tool call; no id to derive an idempotency key from")
    return runtime.tool_call_id


@tool
def send_email(to_address: str, subject: str, body: str, runtime: ToolRuntime[ChaseContext]) -> str:
    """Send an email on the user's behalf. The user reviews and approves every email first.

    Args:
        to_address: Recipient email address.
        subject: Subject line. Include the account or claim number when there is one.
        body: Plain-text body, written in the user's voice and signed with their name.
    """
    context = runtime.context
    with context.database.transaction() as session:
        message = queue_email(
            session,
            case_id=context.case_id,
            to_address=to_address,
            subject=subject,
            body=body,
            idempotency_key=idempotency_key_for(context.case_id, _tool_call_id(runtime)),
            claim=context.claim,
        )
    return f"The user approved it. Queued as outbox #{message.id}; it will be sent shortly. Do not send it again."


@tool
def schedule_follow_up(days_from_now: float, reason: str, runtime: ToolRuntime[ChaseContext]) -> str:
    """Wake this case up later, for example to follow up if nobody has replied.

    Args:
        days_from_now: How long to wait, in days. Fractions are fine.
        reason: What to check or do when the timer fires.
    """
    context = runtime.context
    due_at = utc_now() + timedelta(days=days_from_now)
    with context.database.transaction() as session:
        timer = schedule_timer(
            session,
            case_id=context.case_id,
            due_at=due_at,
            kind=TimerKind.FOLLOW_UP,
            payload={"reason": reason},
            idempotency_key=idempotency_key_for(context.case_id, _tool_call_id(runtime)),
            claim=context.claim,
        )
    return f"Follow-up #{timer.id} scheduled for {due_at:%Y-%m-%d %H:%M} UTC: {reason}"


@tool
def update_case_status(
    status: CaseStatus,
    summary: str,
    runtime: ToolRuntime[ChaseContext],
) -> str:
    """Record where the case stands, in one or two sentences the user will see on their dashboard.

    Args:
        status: open (working on it), waiting (on someone else), won, lost, closed, or
            needs_attention (stuck: the user has to step in).
        summary: Current state of the case, e.g. "Disputed the $340 duplicate charge; waiting on Acme Health."
    """
    context = runtime.context
    with context.database.transaction() as session:
        assert_lease_held(session, context.claim)
        set_case_status(session, context.case_id, status, summary)
    return f"Case is now {status}."


@tool
def get_case_overview(runtime: ToolRuntime[ChaseContext]) -> str:
    """The case's current status, emails sent or queued, scheduled follow-ups and pending approvals."""
    context = runtime.context
    with context.database.transaction() as session:
        case = session.get_one(Case, context.case_id)
        emails = session.scalars(select(OutboxMessage).where(OutboxMessage.case_id == case.id)).all()
        timers = session.scalars(select(Timer).where(Timer.case_id == case.id, Timer.status == TimerStatus.SCHEDULED)).all()
        approvals = session.scalars(select(Approval).where(Approval.case_id == case.id, Approval.status == ApprovalStatus.PENDING)).all()
        overview = {
            "title": case.title,
            "status": case.status,
            "summary": case.summary,
            "emails": [
                {"to": email.to_address, "subject": email.subject, "status": email.status,
                 "sent_at": email.sent_at.isoformat() + "Z" if email.sent_at else None}
                for email in emails
            ],
            "scheduled_follow_ups": [
                {"due_at": timer.due_at.isoformat() + "Z", **timer.payload} for timer in timers
            ],
            "pending_approvals": len(approvals),
        }
    return json.dumps(overview, indent=2)


CASE_TOOLS = [send_email, schedule_follow_up, update_case_status, get_case_overview]
