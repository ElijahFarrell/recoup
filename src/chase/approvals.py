"""Approvals: a run parked on a human decision, for minutes or for days.

When a gated tool (send_email) is called, Deep Agents' human-in-the-loop middleware raises
a LangGraph interrupt and the run stops. The checkpoint holds the paused run; this table
holds what the human needs to see. Any interface can decide it. The decision goes back
through the case inbox like every other input, and a worker resumes the run with
`Command(resume=...)`.
"""

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .constants import (
    DECISION_TO_APPROVAL_STATUS,
    ApprovalStatus,
    Decision,
    EventKind,
    InputKind,
)
from .db import utc_now
from .events import append_event
from .inbox import enqueue_input
from .models import Approval


class ApprovalAlreadyDecided(Exception):
    pass


def record_interrupt(session: Session, case_id: str, interrupt_id: str, hitl_request: dict[str, Any]) -> Approval:
    """Store a pending approval for an interrupt. Replaying the same interrupt returns the same row."""
    existing = session.scalars(select(Approval).where(Approval.interrupt_id == interrupt_id)).first()
    if existing is not None:
        return existing
    approval = Approval(
        case_id=case_id,
        interrupt_id=interrupt_id,
        action_requests=list(hitl_request.get("action_requests", [])),
    )
    session.add(approval)
    session.flush()
    append_event(
        session,
        case_id,
        EventKind.APPROVAL_REQUESTED,
        {"approval_id": approval.id, "action_requests": approval.action_requests},
    )
    return approval


def decide(
    session: Session,
    approval_id: str,
    decision: Decision,
    *,
    via: str,
    message: str | None = None,
) -> Approval:
    """Record a human decision and queue the resume for a worker. The first decision wins.

    Two interfaces can race (Approve on your phone while the CLI sends Reject). The
    UPDATE only matches while the approval is still pending, so exactly one decision
    lands, and the loser gets ApprovalAlreadyDecided (the API turns it into a 409 that
    says who won). Because the resume is queued in the same transaction, only the winner
    queues one.
    """
    hitl_decision: dict[str, Any] = {"type": decision}
    if decision == Decision.REJECT:
        hitl_decision["message"] = message or "The user rejected this action. Do not retry it; ask what to change."
    won_the_race = session.execute(
        update(Approval)
        .where(Approval.id == approval_id, Approval.status == ApprovalStatus.PENDING)
        .values(
            status=DECISION_TO_APPROVAL_STATUS[decision],
            decision=hitl_decision,
            decided_via=via,
            decided_at=utc_now(),
        )
    ).rowcount == 1
    approval = session.get_one(Approval, approval_id, populate_existing=True)
    if not won_the_race:
        raise ApprovalAlreadyDecided(f"{approval_id} was already {approval.status} via {approval.decided_via}")
    append_event(session, approval.case_id, EventKind.APPROVAL_DECIDED, {"approval_id": approval.id, "decision": decision, "via": via})
    enqueue_input(
        session,
        approval.case_id,
        InputKind.APPROVAL_DECISION,
        {
            "approval_id": approval.id,
            "interrupt_id": approval.interrupt_id,
            "decisions": [hitl_decision] * len(approval.action_requests),
        },
        source=via,
    )
    return approval


def approval_to_dict(approval: Approval) -> dict[str, Any]:
    return {
        "id": approval.id,
        "case_id": approval.case_id,
        "status": approval.status,
        "action_requests": approval.action_requests,
        "decision": approval.decision,
        "decided_via": approval.decided_via,
        "created_at": approval.created_at.isoformat() + "Z",
    }
