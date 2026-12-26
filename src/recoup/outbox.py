"""The outbox: how an agent's "send this email" becomes exactly one email.

The agent's send_email tool never talks to a provider. It writes an outbox row keyed by
hash(case_id, tool_call_id). The tool call id is stored in the checkpointed AI message, so
when a crashed step replays, the same tool call produces the same key.

The relay (`deliver_pending`) is the only code that sends. Gmail has no idempotency keys, so
when the relay can't tell whether an email went out, it never tries again by itself.
"""

import hashlib
from datetime import timedelta
from email.utils import parseaddr

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .cases import set_case_status
from .constants import CaseStatus, EventKind, InputKind, OutboxStatus
from .db import Database, insert_once, utc_now
from .email import DeliveryUnknown, EmailConnector, OutgoingEmail
from .events import append_event
from .leases import Claim, assert_lease_held
from .models import Case, InboxItem, OutboxMessage

MAX_SEND_ATTEMPTS = 5
SEND_TIMEOUT = timedelta(minutes=5)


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


def find_conversation(session: Session, case_id: str, to_address: str) -> OutboxMessage | None:
    """The email that started this case's latest conversation with an address, or None.

    Only one the address is already in: a reply quotes the message before it.
    """
    address = to_address.strip().lower()
    if not address:
        return None
    ours = session.scalars(
        select(OutboxMessage).where(OutboxMessage.case_id == case_id, OutboxMessage.thread_id.is_not(None)).order_by(OutboxMessage.id)
    ).all()
    received = session.scalars(
        select(InboxItem.payload).where(InboxItem.case_id == case_id, InboxItem.kind == InputKind.EMAIL_RECEIVED).order_by(InboxItem.id)
    )
    threads = [message.thread_id for message in ours if message.to_address.lower() == address]
    threads += [email["thread_id"] for email in received if email.get("thread_id") and parseaddr(email["from_address"])[1].lower() == address]
    return next((message for message in ours if message.thread_id == threads[-1]), None) if threads else None


def deliver_pending(database: Database, connector: EmailConnector, limit: int = 20) -> int:
    """Send pending outbox rows. Returns how many were sent.

    Each row is claimed first (pending → sending), so of two relays only one sends it.
    A provider error is handled per row, so one bad email never blocks the others:

    - The email surely didn't go out: the row goes back to pending for the next pass, until
      MAX_SEND_ATTEMPTS.
    - Nobody can tell (the connection broke, or a relay died mid-send): the row is marked
      failed and the case needs attention. A missing email is easy to resend; a duplicate
      can't be taken back.
    """
    _give_up_on_abandoned_sends(database)
    with database.transaction() as session:
        pending_ids = session.scalars(
            select(OutboxMessage.id).where(OutboxMessage.status == OutboxStatus.PENDING).order_by(OutboxMessage.id).limit(limit)
        ).all()

    sent_count = 0
    for outbox_id in pending_ids:
        outgoing = _claim(database, outbox_id)
        if outgoing is None:
            continue
        email, idempotency_key = outgoing
        try:
            receipt = connector.send(email, idempotency_key=idempotency_key)
        except Exception as error:
            _record_send_failure(database, outbox_id, error)
            continue

        with database.transaction() as session:
            message = session.get(OutboxMessage, outbox_id)
            if message is None:
                continue  # the user deleted the case while it went out
            message.status = OutboxStatus.SENT
            message.sent_at = utc_now()
            message.provider_message_id = receipt.provider_message_id
            message.thread_id = receipt.thread_id
            append_event(
                session,
                message.case_id,
                EventKind.EMAIL_SENT,
                {"outbox_id": message.id, "to": message.to_address, "subject": message.subject},
            )
        sent_count += 1
    return sent_count


def _claim(database: Database, outbox_id: int) -> tuple[OutgoingEmail, str] | None:
    """Mark one row as being sent. None if another relay got there first."""
    with database.transaction() as session:
        claimed = session.execute(
            update(OutboxMessage)
            .where(OutboxMessage.id == outbox_id, OutboxMessage.status == OutboxStatus.PENDING)
            .values(status=OutboxStatus.SENDING, attempts=OutboxMessage.attempts + 1, sent_at=utc_now())
        ).rowcount == 1
        if not claimed:
            return None
        message = session.get_one(OutboxMessage, outbox_id)
        conversation = find_conversation(session, message.case_id, message.to_address)
        email = OutgoingEmail(
            case_id=message.case_id,
            owner_id=session.get_one(Case, message.case_id).owner_id,
            to_address=message.to_address,
            subject=message.subject,
            body=message.body,
            thread_id=conversation.thread_id if conversation else None,
        )
        return email, message.idempotency_key


def _give_up_on_abandoned_sends(database: Database) -> None:
    with database.transaction() as session:
        abandoned_ids = session.scalars(
            select(OutboxMessage.id).where(OutboxMessage.status == OutboxStatus.SENDING, OutboxMessage.sent_at < utc_now() - SEND_TIMEOUT)
        ).all()
    for outbox_id in abandoned_ids:
        _record_send_failure(database, outbox_id, DeliveryUnknown("the relay stopped while sending"))


def _record_send_failure(database: Database, outbox_id: int, error: Exception) -> None:
    with database.transaction() as session:
        message = session.get(OutboxMessage, outbox_id)
        if message is None:
            return  # the user deleted the case meanwhile
        message.last_error = f"{type(error).__name__}: {error}"[:2000]
        message.sent_at = None
        is_unsure = isinstance(error, DeliveryUnknown)
        gave_up = is_unsure or message.attempts >= MAX_SEND_ATTEMPTS
        message.status = OutboxStatus.FAILED if gave_up else OutboxStatus.PENDING
        append_event(
            session,
            message.case_id,
            EventKind.EMAIL_SEND_FAILED,
            {
                "outbox_id": message.id, "to": message.to_address, "subject": message.subject,
                "attempts": message.attempts, "error": message.last_error, "gave_up": gave_up,
            },
        )
        if gave_up:
            set_case_status(
                session, message.case_id, CaseStatus.NEEDS_ATTENTION,
                f"The email to {message.to_address} may not have gone out. Check your Sent folder before trying again."
                if is_unsure
                else f"Couldn't send the email to {message.to_address} after {message.attempts} tries.",
            )
