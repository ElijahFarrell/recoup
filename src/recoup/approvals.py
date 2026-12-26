"""Approvals: a run parked on a human decision, for minutes or for days.

When a gated tool (send_email) is called, LangChain's human-in-the-loop middleware raises a
LangGraph interrupt for that one call. The other calls the agent made with it still run, then
the run stops. The checkpoint holds the paused run; this table holds what the human needs to see. Any interface can decide it. The decision goes back
through the case inbox like every other input, and a worker resumes the run with
`Command(resume=...)`.
"""

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .constants import (
    DECISION_TO_APPROVAL_STATUS,
    REJECTED_WITHOUT_A_NOTE,
    ApprovalStatus,
    Decision,
    EventKind,
    InputKind,
)
from .db import utc_now
from .events import append_event
from .inbox import enqueue_input
from .memory import words_from_memory
from .models import Approval
from .outbox import Sender, pick_sender
from .web_safety import is_address_from_web


class ApprovalAlreadyDecided(Exception):
    pass


class NotAnOption(Exception):
    """The mailbox picked for an email isn't one it can go out from."""


def record_interrupt(session: Session, case_id: str, interrupt_id: str, tool_approval: dict[str, Any]) -> Approval:
    """Store a pending approval for an interrupt. Replaying the same interrupt returns the same row."""
    existing = session.scalars(select(Approval).where(Approval.interrupt_id == interrupt_id)).first()
    if existing is not None:
        return existing
    args = tool_approval["args"]
    to_address = args.get("to_address", "")  # only emails have one
    sender = pick_sender(session, case_id, to_address, args.get("from_address")) if to_address else Sender(None, [], None)
    approval = Approval(
        case_id=case_id,
        from_address=sender.address,
        interrupt_id=interrupt_id,
        action_requests=[{"name": tool_approval["name"], "args": tool_approval["args"]}],
    )
    session.add(approval)
    session.flush()
    append_event(
        session,
        case_id,
        EventKind.APPROVAL_REQUESTED,
        {
            "approval_id": approval.id,
            "action_requests": approval.action_requests,
            # Which words come from memory, so the user can check them before they approve.
            "from_memory": words_from_memory(session, case_id, args),
            "address_from_web": is_address_from_web(session, case_id, to_address),
            # The subject it really goes out under, if it's a reply.
            "reply_subject": f"Re: {sender.reply_to.subject.removeprefix('Re: ')}" if sender.reply_to else None,
            "from_address": sender.address,
            "from_options": sender.options,
        },
    )
    return approval


def find_approved(session: Session, case_id: str, args: dict[str, Any]) -> Approval | None:
    """The user's latest yes to exactly this."""
    approved = select(Approval).where(Approval.case_id == case_id, Approval.status == ApprovalStatus.APPROVED).order_by(Approval.decided_at.desc())
    return next(
        (approval for approval in session.scalars(approved) if any(args.items() <= request["args"].items() for request in approval.action_requests)),
        None,
    )


def replace_pending(session: Session, case_id: str) -> None:
    """Withdraw drafts still waiting: the user wrote something new, so the run they paused is gone."""
    for approval in session.scalars(select(Approval).where(Approval.case_id == case_id, Approval.status == ApprovalStatus.PENDING)):
        approval.status = ApprovalStatus.REPLACED
        append_event(session, case_id, EventKind.APPROVAL_REPLACED, {"approval_id": approval.id})


def decide(
    session: Session,
    approval_id: str,
    decision: Decision,
    *,
    via: str,
    by: str,
    message: str | None = None,
    from_address: str | None = None,
) -> Approval:
    """Record a human decision and queue the resume for a worker. The first decision wins.

    Two interfaces can race (Approve on your phone while the CLI sends Reject). The
    UPDATE only matches while the approval is still pending, so exactly one decision
    lands, and the loser gets ApprovalAlreadyDecided (the API turns it into a 409 that
    says who won). Because the resume is queued in the same transaction, only the winner
    queues one.

    `from_address` is the mailbox the user picked for an email, if not the one on the card.
    """
    hitl_decision: dict[str, Any] = {"type": decision}
    if decision == Decision.REJECT:
        hitl_decision["message"] = message or REJECTED_WITHOUT_A_NOTE
    won_the_race = session.execute(
        update(Approval)
        .where(Approval.id == approval_id, Approval.status == ApprovalStatus.PENDING)
        .values(
            status=DECISION_TO_APPROVAL_STATUS[decision],
            decision=hitl_decision,
            decided_via=via,
            decided_by=by,
            decided_at=utc_now(),
        )
    ).rowcount == 1
    approval = session.get_one(Approval, approval_id, populate_existing=True)
    if not won_the_race:
        raise ApprovalAlreadyDecided(
            f"{approval_id} was withdrawn: something new arrived on the case first"
            if approval.status == ApprovalStatus.REPLACED
            else f"{approval_id} was already {approval.status} via {approval.decided_via}"
        )
    if from_address and from_address != approval.from_address:
        to_address = approval.action_requests[0]["args"].get("to_address", "")
        if from_address not in pick_sender(session, approval.case_id, to_address, from_address).options:
            raise NotAnOption(f"this can't go out from {from_address}")
        approval.from_address = from_address
    append_event(
        session, approval.case_id, EventKind.APPROVAL_DECIDED,
        {"approval_id": approval.id, "decision": decision, "via": via, "from_address": approval.from_address},
    )
    enqueue_input(
        session,
        approval.case_id,
        InputKind.APPROVAL_DECISION,
        {
            "approval_id": approval.id,
            "interrupt_id": approval.interrupt_id,
            "decisions": [hitl_decision],
        },
        source=via,
        author_id=by,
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
