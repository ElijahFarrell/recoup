"""The outbox: how an agent's "send this email" becomes exactly one email.

The agent's send_email tool never talks to a provider. It writes an outbox row keyed by
hash(case_id, tool_call_id). The tool call id is stored in the checkpointed AI message, so
when a crashed step replays, the same tool call produces the same key.

The relay (`deliver_pending`) is the only code that sends. It passes the same key to the
connector, so a relay that crashes between "sent" and "marked sent" doesn't double-send
either, as long as the provider honors idempotency keys.
"""

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from .cases import set_case_status
from .constants import CaseStatus, EventKind, OutboxStatus
from .db import Database, insert_once, utc_now
from .email import EmailConnector, OutgoingEmail
from .events import append_event
from .leases import Claim, assert_lease_held
from .models import OutboxMessage

MAX_SEND_ATTEMPTS = 5


def idempotency_key_for(case_id: str, tool_call_id: str) -> str:
    return hashlib.sha256(f"{case_id}:{tool_call_id}".encode()).hexdigest()


def queue_email(
    session: Session,
    *,
    case_id: str,
    to_address: str,
    subject: str,
    body: str,
    idempotency_key: str,
    claim: Claim | None,
) -> OutboxMessage:
    """Queue an email once per idempotency key. A replay gets the original row back.

    The `email.queued` event is only written on the first insert, so a replayed step
    leaves no trace in the log either.
    """
    assert_lease_held(session, claim)
    message, inserted = insert_once(
        session,
        OutboxMessage(case_id=case_id, to_address=to_address, subject=subject, body=body, idempotency_key=idempotency_key),
        OutboxMessage.idempotency_key == idempotency_key,
    )
    if inserted:
        append_event(session, case_id, EventKind.EMAIL_QUEUED, {"outbox_id": message.id, "to": to_address, "subject": subject})
    return message


def deliver_pending(database: Database, connector: EmailConnector, limit: int = 20) -> int:
    """Send pending outbox rows. Returns how many were sent.

    A provider error is handled per row, so one bad email never blocks the others: the
    attempt is counted, the row stays pending for the next pass, and an
    `email.send_failed` event is logged. After MAX_SEND_ATTEMPTS the row is marked failed
    and the case needs attention.

    Not handled yet: two relays running at once could both pick the same row. The
    provider-side idempotency key makes that a duplicate API call, not a duplicate email.
    The fix is to claim rows first (status = sending, with a lease), like cases.
    """
    with database.transaction() as session:
        pending_ids = session.scalars(
            select(OutboxMessage.id).where(OutboxMessage.status == OutboxStatus.PENDING).order_by(OutboxMessage.id).limit(limit)
        ).all()

    sent_count = 0
    for outbox_id in pending_ids:
        with database.transaction() as session:
            message = session.get_one(OutboxMessage, outbox_id)
            if message.status != OutboxStatus.PENDING:
                continue
            outgoing = OutgoingEmail(
                case_id=message.case_id, to_address=message.to_address, subject=message.subject, body=message.body
            )
            idempotency_key = message.idempotency_key

        try:
            receipt = connector.send(outgoing, idempotency_key=idempotency_key)
        except Exception as error:
            _record_send_failure(database, outbox_id, error)
            continue

        with database.transaction() as session:
            message = session.get_one(OutboxMessage, outbox_id)
            message.status = OutboxStatus.SENT
            message.attempts += 1
            message.sent_at = utc_now()
            message.provider_message_id = receipt.provider_message_id
            append_event(
                session,
                message.case_id,
                EventKind.EMAIL_SENT,
                {"outbox_id": message.id, "to": message.to_address, "subject": message.subject},
            )
        sent_count += 1
    return sent_count


def _record_send_failure(database: Database, outbox_id: int, error: Exception) -> None:
    with database.transaction() as session:
        message = session.get_one(OutboxMessage, outbox_id)
        message.attempts += 1
        message.last_error = f"{type(error).__name__}: {error}"[:2000]
        gave_up = message.attempts >= MAX_SEND_ATTEMPTS
        append_event(
            session,
            message.case_id,
            EventKind.EMAIL_SEND_FAILED,
            {"outbox_id": message.id, "attempts": message.attempts, "error": message.last_error, "gave_up": gave_up},
        )
        if gave_up:
            message.status = OutboxStatus.FAILED
            set_case_status(
                session, message.case_id, CaseStatus.NEEDS_ATTENTION,
                f"Couldn't send the email to {message.to_address} after {message.attempts} tries.",
            )
