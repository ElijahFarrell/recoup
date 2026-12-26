"""Finds the companies' answers in the user's Gmail and puts them in the inbox of the case they belong to.

It only opens conversations that Recoup started. It's asked while someone has the app open and once a
day (vercel_app.py), and it leaves a conversation alone for a few minutes after each look.
"""

import logging
from datetime import timedelta

from sqlalchemy import or_, select, update

from .constants import FINISHED_CASE_STATUSES, InputKind, InputSource, OutboxStatus
from .connectors import ConnectorError
from .db import Database, insert_once, utc_now
from .email.mailbox import Mailbox, MailboxEmail
from .inbox import enqueue_input
from .models import Case, OutboxMessage, ReceivedEmail

logger = logging.getLogger("recoup.email_replies")

LOOK_AGAIN_AFTER = timedelta(minutes=4)
MAX_CONVERSATIONS = 10


def collect_replies(database: Database, mailbox: Mailbox, owner_id: str) -> int:
    """Returns how many new emails arrived for the owner's open cases."""
    with database.transaction() as session:
        due_ids = session.scalars(
            select(OutboxMessage.id)
            .join(Case, Case.id == OutboxMessage.case_id)
            .where(
                Case.owner_id == owner_id, Case.status.not_in(FINISHED_CASE_STATUSES),
                OutboxMessage.status == OutboxStatus.SENT, OutboxMessage.thread_id.is_not(None), _is_due(),
            )
            .order_by(OutboxMessage.replies_checked_at.asc().nulls_first(), OutboxMessage.id)
            .limit(MAX_CONVERSATIONS)
        ).all()
    new_count = 0
    for outbox_id in due_ids:
        conversation = _claim_look(database, outbox_id)
        if conversation is None:
            continue
        case_id, thread_id, mailbox_address = conversation
        try:
            emails = mailbox.read_thread(owner_id, thread_id, mailbox_address)
        except ConnectorError:
            logger.warning("couldn't look for replies to email %s; trying again later", outbox_id, exc_info=True)
            continue
        new_count += _add_to_case(database, case_id, emails)
    return new_count


def _is_due():
    return or_(OutboxMessage.replies_checked_at.is_(None), OutboxMessage.replies_checked_at < utc_now() - LOOK_AGAIN_AFTER)


def _claim_look(database: Database, outbox_id: int) -> tuple[str, str, str | None] | None:
    """The case, the conversation to look at and the user's mailbox it's in. None if another tab is already looking."""
    with database.transaction() as session:
        claimed = session.execute(
            update(OutboxMessage)
            .where(OutboxMessage.id == outbox_id, _is_due())
            .values(replies_checked_at=utc_now())
            .execution_options(synchronize_session=False)
        ).rowcount == 1
        if not claimed:
            return None
        message = session.get_one(OutboxMessage, outbox_id)
        return message.case_id, message.thread_id, message.from_address


def _add_to_case(database: Database, case_id: str, emails: list[MailboxEmail]) -> int:
    with database.transaction() as session:
        # Locked, so the case can't be deleted in between.
        if session.get(Case, case_id, with_for_update=True) is None:
            return 0
        sent_by_us = set(session.scalars(select(OutboxMessage.provider_message_id).where(OutboxMessage.case_id == case_id)))
        new_count = 0
        for email in emails:
            if not email.is_incoming or email.message_id in sent_by_us:
                continue
            _, is_new = insert_once(
                session, ReceivedEmail(case_id=case_id, message_id=email.message_id),
                ReceivedEmail.case_id == case_id, ReceivedEmail.message_id == email.message_id,
            )
            if is_new:
                enqueue_input(session, case_id, InputKind.EMAIL_RECEIVED, _payload(email), source=InputSource.EMAIL)
                new_count += 1
        return new_count


def _payload(email: MailboxEmail) -> dict[str, object]:
    return {
        "from_address": email.sender, "subject": email.subject, "body": email.text, "thread_id": email.thread_id,
        "attachments": [attachment.name for attachment in email.attachments],
    }
