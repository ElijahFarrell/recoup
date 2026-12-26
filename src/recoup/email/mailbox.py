"""Reading the user's Gmail as plain records, so nothing else deals with Gmail's own format."""

from dataclasses import dataclass
from typing import Any, Protocol

from ..connectors import ConnectorError, Connectors, ReadAction, ask_each, ask_until_found
from ..constants import ConnectorName
from ..email_accounts import EmailAccount

BODY_CHARS = 8_000

SENT, INBOX = "SENT", "INBOX"
NEVER_INCOMING = {"DRAFT", "SPAM", "TRASH"}


@dataclass(frozen=True)
class EmailAttachment:
    message_id: str
    attachment_id: str
    name: str
    mailbox: str = ""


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
    # The user's address it was found under.
    mailbox: str = ""


@dataclass(frozen=True)
class SearchResult:
    emails: list[MailboxEmail]
    # The user's addresses that couldn't be searched just now.
    unreachable: tuple[str, ...] = ()


class Mailbox(Protocol):
    def search(self, owner_id: str, query: str, limit: int) -> SearchResult:
        """Emails matching a Gmail search, up to `limit` from each of the user's addresses. `text` is only a short preview."""
        ...

    def read_thread(self, owner_id: str, thread_id: str, address: str | None = None) -> list[MailboxEmail]:
        """Every email in one conversation, oldest first. `address` is the user's address it's under, if that's known."""
        ...

    def download(self, owner_id: str, attachment: EmailAttachment) -> bytes: ...


class GmailMailbox:
    def __init__(self, connectors: Connectors) -> None:
        self.connectors = connectors

    def search(self, owner_id: str, query: str, limit: int) -> SearchResult:
        arguments = {"query": query, "max_results": limit, "verbose": False}
        emails, unreachable = ask_each(
            self._accounts(owner_id), lambda account: self._read(owner_id, ReadAction.SEARCH_GMAIL, arguments, account, preview_only=True)
        )
        return SearchResult(sorted(emails, key=lambda email: email.received_at, reverse=True), tuple(unreachable))

    def read_thread(self, owner_id: str, thread_id: str, address: str | None = None) -> list[MailboxEmail]:
        emails = ask_until_found(
            self._accounts(owner_id, address),
            lambda account: self._read(owner_id, ReadAction.READ_GMAIL_THREAD, {"thread_id": thread_id}, account, preview_only=False),
        )
        return sorted(emails, key=lambda email: email.received_at)

    def download(self, owner_id: str, attachment: EmailAttachment) -> bytes:
        arguments = {"message_id": attachment.message_id, "attachment_id": attachment.attachment_id, "file_name": attachment.name}
        [account] = self._accounts(owner_id, attachment.mailbox)
        return self.connectors.download(self.connectors.read(owner_id, ReadAction.GET_GMAIL_ATTACHMENT, arguments, account)["file"])

    def _accounts(self, owner_id: str, address: str | None = None) -> list[EmailAccount]:
        accounts = self.connectors.email_accounts(owner_id, ConnectorName.GMAIL)
        if address is None:
            return accounts
        if not (matching := [account for account in accounts if account.address == address]):
            raise ConnectorError(f"{address} isn't connected any more")
        return matching

    def _read(self, owner_id: str, action: ReadAction, arguments: dict[str, Any], account: EmailAccount, *, preview_only: bool) -> list[MailboxEmail]:
        messages = self.connectors.read(owner_id, action, arguments, account).get("messages") or []
        return [_to_email(message, account.address, preview_only=preview_only) for message in messages]


@dataclass(frozen=True)
class Accounts:
    """Everything that reaches the user's own accounts. All of it needs a Composio key."""

    connectors: Connectors
    mailbox: Mailbox


def _to_email(message: dict[str, Any], mailbox: str, *, preview_only: bool) -> MailboxEmail:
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
            EmailAttachment(message["messageId"], attachment["attachmentId"], attachment["filename"], mailbox)
            for attachment in message.get("attachmentList") or []
            if attachment.get("filename") and attachment.get("attachmentId")
        ),
        is_incoming=_is_incoming(set(message.get("labelIds") or [])),
        mailbox=mailbox,
    )


def _is_incoming(labels: set[str]) -> bool:
    """An email someone sends to themselves is both sent and in the inbox. That counts."""
    return not labels & NEVER_INCOMING and (SENT not in labels or INBOX in labels)
