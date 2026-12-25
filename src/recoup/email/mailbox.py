"""Reading the user's Gmail as plain records, so nothing else deals with Gmail's own format."""

from dataclasses import dataclass
from typing import Any, Protocol

from ..connectors import Connectors, ReadAction

BODY_CHARS = 8_000

SENT, INBOX = "SENT", "INBOX"
NEVER_INCOMING = {"DRAFT", "SPAM", "TRASH"}


@dataclass(frozen=True)
class EmailAttachment:
    message_id: str
    attachment_id: str
    name: str


@dataclass(frozen=True)
class MailboxEmail:
    message_id: str
    thread_id: str
    sender: str
    subject: str
    received_at: str
    text: str
    attachments: tuple[EmailAttachment, ...] = ()
    # False for the user's own emails, drafts and spam.
    is_incoming: bool = True


class Mailbox(Protocol):
    def search(self, owner_id: str, query: str, limit: int) -> list[MailboxEmail]:
        """Emails matching a Gmail search. `text` is only a short preview."""
        ...

    def read_thread(self, owner_id: str, thread_id: str) -> list[MailboxEmail]:
        """Every email in one conversation, oldest first."""
        ...

    def download(self, owner_id: str, attachment: EmailAttachment) -> bytes: ...


class GmailMailbox:
    def __init__(self, connectors: Connectors) -> None:
        self.connectors = connectors

    def search(self, owner_id: str, query: str, limit: int) -> list[MailboxEmail]:
        data = self.connectors.read(owner_id, ReadAction.SEARCH_GMAIL, {"query": query, "max_results": limit, "verbose": False})
        return [_to_email(message, preview_only=True) for message in data.get("messages") or []]

    def read_thread(self, owner_id: str, thread_id: str) -> list[MailboxEmail]:
        data = self.connectors.read(owner_id, ReadAction.READ_GMAIL_THREAD, {"thread_id": thread_id})
        emails = [_to_email(message, preview_only=False) for message in data.get("messages") or []]
        return sorted(emails, key=lambda email: email.received_at)

    def download(self, owner_id: str, attachment: EmailAttachment) -> bytes:
        arguments = {"message_id": attachment.message_id, "attachment_id": attachment.attachment_id, "file_name": attachment.name}
        return self.connectors.download(self.connectors.read(owner_id, ReadAction.GET_GMAIL_ATTACHMENT, arguments)["file"])


@dataclass(frozen=True)
class Accounts:
    """Everything that reaches the user's own accounts. All of it needs a Composio key."""

    connectors: Connectors
    mailbox: Mailbox


def _to_email(message: dict[str, Any], *, preview_only: bool) -> MailboxEmail:
    preview = (message.get("preview") or {}).get("body") or ""
    text = preview if preview_only else message.get("messageText") or preview
    return MailboxEmail(
        message_id=message.get("messageId") or "",
        thread_id=message.get("threadId") or "",
        sender=message.get("sender") or "",
        subject=message.get("subject") or "",
        received_at=str(message.get("messageTimestamp") or ""),
        text=text[:BODY_CHARS],
        attachments=tuple(
            EmailAttachment(message["messageId"], attachment["attachmentId"], attachment["filename"])
            for attachment in message.get("attachmentList") or []
            if attachment.get("filename") and attachment.get("attachmentId")
        ),
        is_incoming=_is_incoming(set(message.get("labelIds") or [])),
    )


def _is_incoming(labels: set[str]) -> bool:
    """An email someone sends to themselves is both sent and in the inbox. That counts."""
    return not labels & NEVER_INCOMING and (SENT not in labels or INBOX in labels)
