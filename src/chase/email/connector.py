"""The seam between Chase and whatever actually sends email.

Fake now. Later: a Composio-backed connector (Gmail send, plus the new-message trigger
feeding /webhooks/email). Only the outbox relay calls `send`.
"""

import secrets
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class OutgoingEmail:
    case_id: str
    to_address: str
    subject: str
    body: str


@dataclass(frozen=True)
class SendReceipt:
    provider_message_id: str


class EmailConnector(Protocol):
    def send(self, email: OutgoingEmail, *, idempotency_key: str) -> SendReceipt:
        """Send one email. Calling again with the same key must not send it twice."""
        ...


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
        print(f"[fake email] to={email.to_address} subject={email.subject!r} key={idempotency_key[:12]}…")
        return receipt
