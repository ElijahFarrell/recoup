"""Sending email: from the user's own Gmail, or a fake that only records it.

Only the outbox relay calls `send`, and only for emails the user approved.
"""

import logging
import secrets
from dataclasses import dataclass, field
from typing import Protocol

from ..connectors import ConnectorOutcomeUnknown, Connectors

logger = logging.getLogger("recoup.email")


@dataclass(frozen=True)
class OutgoingEmail:
    case_id: str
    owner_id: str
    to_address: str
    subject: str
    body: str
    # The user's mailbox it goes out from. None is their default.
    from_address: str | None = None
    # The conversation it belongs in. None starts a new one.
    thread_id: str | None = None


@dataclass(frozen=True)
class SendReceipt:
    provider_message_id: str
    # The conversation it's in, where replies will be. None if there's no real mailbox.
    thread_id: str | None = None


class DeliveryUnknown(RuntimeError):
    """The email may or may not have gone out, so sending it again could send it twice."""


class EmailConnector(Protocol):
    def send(self, email: OutgoingEmail, *, idempotency_key: str) -> SendReceipt:
        """Send one email. Raises DeliveryUnknown if it can't tell whether it went out; any
        other error means it didn't, and the relay may try again."""
        ...


@dataclass
class GmailConnector:
    """Sends from the owner's Gmail. Gmail has no idempotency keys, so it can't use ours."""

    connectors: Connectors

    def send(self, email: OutgoingEmail, *, idempotency_key: str) -> SendReceipt:
        try:
            if email.thread_id:
                sent = self.connectors.reply_gmail(
                    email.owner_id, from_address=email.from_address, thread_id=email.thread_id, to_address=email.to_address, body=email.body
                )
            else:
                sent = self.connectors.send_gmail(
                    email.owner_id, from_address=email.from_address, to_address=email.to_address, subject=email.subject, body=email.body
                )
        except ConnectorOutcomeUnknown as error:
            raise DeliveryUnknown(str(error)) from error
        return SendReceipt(provider_message_id=sent["id"], thread_id=sent.get("threadId"))


@dataclass
class FakeEmailConnector:
    """Records emails instead of sending them, and honors idempotency keys like a real provider."""

    sent: list[OutgoingEmail] = field(default_factory=list)
    receipts_by_key: dict[str, SendReceipt] = field(default_factory=dict)

    def send(self, email: OutgoingEmail, *, idempotency_key: str) -> SendReceipt:
        if idempotency_key in self.receipts_by_key:
            return self.receipts_by_key[idempotency_key]
        receipt = SendReceipt(provider_message_id=f"fake_{secrets.token_hex(6)}")
        self.sent.append(email)
        self.receipts_by_key[idempotency_key] = receipt
        logger.info("[fake email] to=%s subject=%r key=%s…", email.to_address, email.subject, idempotency_key[:12])
        return receipt
