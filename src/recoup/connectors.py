"""The user's connected accounts (Gmail, Outlook, Drive, Calendar), through Composio.

Composio holds the sign-ins and makes the calls. Recoup only has an API key and asks for a
call on behalf of one owner. There are exactly two ways through here:

- `read` runs an action from ReadAction, and `download` fetches a file one of them points to. They only look things up.
- `send_gmail` and `reply_gmail` send one email. Only the outbox relay calls them, after the user approved it.
"""

import logging
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Any

import httpx
from composio import Composio
from composio.exceptions import ComposioError
from composio_client import APIConnectionError, APIError, InternalServerError

from .constants import CONNECTOR_LABELS, ConnectorName
from .db import Database
from .email_accounts import EmailAccount, accounts_of, ids_of, remember_accounts
from .files import MAX_FILE_BYTES

logger = logging.getLogger("recoup.connectors")

# Pinned, so Composio can't change a tool's inputs or outputs under a running worker.
# Current versions: https://docs.composio.dev/toolkits/<name>
TOOLKIT_VERSIONS = {
    ConnectorName.GMAIL: "20261216_01",
    ConnectorName.OUTLOOK: "20261219_00",
    ConnectorName.GOOGLE_DRIVE: "20261208_00",
    ConnectorName.GOOGLE_CALENDAR: "20261221_00",
}

SEND_GMAIL_ACTION = "GMAIL_SEND_EMAIL"
REPLY_GMAIL_ACTION = "GMAIL_REPLY_TO_THREAD"
# What tells an email account's own address.
PROFILE_ACTIONS = {ConnectorName.GMAIL: "GMAIL_GET_PROFILE", ConnectorName.OUTLOOK: "OUTLOOK_GET_PROFILE"}
ACTIVE = "ACTIVE"
DOWNLOAD_TIMEOUT_SECONDS = 30


class ReadAction(StrEnum):
    SEARCH_GMAIL = "GMAIL_FETCH_EMAILS"
    READ_GMAIL_THREAD = "GMAIL_FETCH_MESSAGE_BY_THREAD_ID"
    GET_GMAIL_ATTACHMENT = "GMAIL_GET_ATTACHMENT"
    SEARCH_OUTLOOK = "OUTLOOK_SEARCH_MESSAGES"
    READ_OUTLOOK_EMAIL = "OUTLOOK_GET_MESSAGE"
    LIST_OUTLOOK_ATTACHMENTS = "OUTLOOK_LIST_OUTLOOK_ATTACHMENTS"
    GET_OUTLOOK_ATTACHMENT = "OUTLOOK_DOWNLOAD_OUTLOOK_ATTACHMENT"
    SEARCH_DRIVE = "GOOGLEDRIVE_FIND_FILE"
    DOWNLOAD_DRIVE_FILE = "GOOGLEDRIVE_DOWNLOAD_FILE"
    SEARCH_CALENDAR = "GOOGLECALENDAR_FIND_EVENT"


class ConnectorError(RuntimeError):
    """The call failed: not connected, refused, rate limited, or the provider is down."""


class ConnectorOutcomeUnknown(ConnectorError):
    """The connection broke before an answer came, so the call may or may not have worked."""


def make_composio_client() -> Composio:
    """Reads COMPOSIO_API_KEY from the environment. Usage tracking is off."""
    return Composio(toolkit_versions={name.value: version for name, version in TOOLKIT_VERSIONS.items()}, allow_tracking=False)


class Connectors:
    def __init__(self, client: Composio, database: Database | None = None) -> None:
        """Without a `database`, everyone has one email account of each kind."""
        self.client = client
        self.database = database

    # ---------- which accounts are connected ----------

    def connected(self, owner_id: str) -> frozenset[ConnectorName]:
        """Asks Composio, and brings our own list of email accounts up to date on the way."""
        active = sorted((account for account in self._accounts(owner_id) if account.status == ACTIVE), key=lambda account: account.created_at)
        names = {account.id: ConnectorName(account.toolkit.slug) for account in active}
        if self.database:
            emails = {account_id: name for account_id, name in names.items() if name in PROFILE_ACTIONS}
            remember_accounts(self.database, owner_id, emails, lambda account_id, name: self._find_address(owner_id, account_id, name))
        return frozenset(names.values())

    def email_accounts(self, owner_id: str, name: ConnectorName) -> list[EmailAccount]:
        """The default one comes first. Raises ConnectorError if there is none."""
        if self.database is None:
            return [EmailAccount(address="")]
        with self.database.transaction() as session:
            accounts = accounts_of(session, owner_id, name)
        if not accounts:
            raise ConnectorError(f"{CONNECTOR_LABELS[name]} isn't connected")
        return accounts

    def _find_address(self, owner_id: str, account_id: str, name: ConnectorName) -> str | None:
        try:
            profile = self._execute(owner_id, PROFILE_ACTIONS[name], {}, account_id)
        except ConnectorError:
            logger.warning("couldn't ask account %s for its address; trying again later", account_id, exc_info=True)
            return None
        return profile.get("emailAddress") or profile.get("mail") or profile.get("userPrincipalName")

    def sign_in_link(self, owner_id: str, name: ConnectorName, return_to: str) -> str:
        """Where the user signs in. They land on `return_to` afterwards."""
        try:
            configs = self.client.auth_configs.list(toolkit_slug=name.value, is_composio_managed=True).items
            config_id = configs[0].id if configs else self.client.auth_configs.create(
                toolkit=name.value, options={"type": "use_composio_managed_auth"}
            ).id
            return self.client.connected_accounts.link(owner_id, config_id, callback_url=return_to, allow_multiple=True).redirect_url
        except (ComposioError, APIError) as error:
            raise ConnectorError(str(error)) from error

    def disconnect(self, owner_id: str, name: ConnectorName, address: str | None = None) -> None:
        """All accounts of one kind, or only the email account with this address."""
        ids = None if address is None else self._ids_of(owner_id, name, address)
        for account in self._accounts(owner_id):
            if account.toolkit.slug == name and (ids is None or account.id in ids):
                self.client.connected_accounts.delete(account.id, revoke_on_delete=True)
        self.connected(owner_id)

    def disconnect_all(self, owner_id: str) -> None:
        for account in self._accounts(owner_id):
            self.client.connected_accounts.delete(account.id, revoke_on_delete=True)

    def _ids_of(self, owner_id: str, name: ConnectorName, address: str) -> set[str]:
        """Usually one. More if they signed in to the same address again."""
        with self.database.transaction() as session:
            return ids_of(session, owner_id, name, address)

    def _accounts(self, owner_id: str) -> list[Any]:
        try:
            return self.client.connected_accounts.list(user_ids=[owner_id], toolkit_slugs=[name.value for name in ConnectorName]).items
        except (ComposioError, APIError) as error:
            raise ConnectorError(str(error)) from error

    # ---------- calls ----------

    def read(self, owner_id: str, action: ReadAction, arguments: Mapping[str, Any], account: EmailAccount | None = None) -> dict[str, Any]:
        return self._execute(owner_id, action.value, arguments, account.account_id if account else None)

    def download(self, file: Mapping[str, Any]) -> bytes:
        """The content of a file that a `read` answered with. Composio hands out a short-lived link to it."""
        content = bytearray()
        try:
            with httpx.stream("GET", file["s3url"], timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    content += chunk
                    if len(content) > MAX_FILE_BYTES:
                        break  # keep_file refuses it and says why; no need for the rest
        except httpx.HTTPError as error:
            raise ConnectorError(f"the file didn't download ({type(error).__name__})") from error
        return bytes(content)

    def send_gmail(self, owner_id: str, *, from_address: str | None, to_address: str, subject: str, body: str) -> dict[str, Any]:
        """Send one email from one of the owner's Gmails. Returns Gmail's record of it."""
        arguments = {"recipient_email": to_address, "subject": subject, "body": body}
        return self._execute(owner_id, SEND_GMAIL_ACTION, arguments, self._sender_id(owner_id, from_address))

    def reply_gmail(self, owner_id: str, *, from_address: str | None, thread_id: str, to_address: str, body: str) -> dict[str, Any]:
        """Send one email in a conversation. Gmail gives it that subject and quotes the last message."""
        arguments = {"thread_id": thread_id, "recipient_email": to_address, "message_body": body}
        return self._execute(owner_id, REPLY_GMAIL_ACTION, arguments, self._sender_id(owner_id, from_address))

    def _sender_id(self, owner_id: str, from_address: str | None) -> str | None:
        """The default account if no address was picked. Never another one than was picked."""
        accounts = self.email_accounts(owner_id, ConnectorName.GMAIL)
        if from_address is None:
            return accounts[0].account_id
        account = next((account for account in accounts if account.address == from_address), None)
        if account is None:
            raise ConnectorError(f"{from_address} isn't connected any more")
        return account.account_id

    def _execute(self, owner_id: str, action: str, arguments: Mapping[str, Any], account_id: str | None = None) -> dict[str, Any]:
        which = {"connected_account_id": account_id} if account_id else {}
        try:
            response = self.client.tools.execute(action, dict(arguments), user_id=owner_id, **which)
        except (APIConnectionError, InternalServerError) as error:
            raise ConnectorOutcomeUnknown(str(error)) from error
        except (ComposioError, APIError) as error:
            raise ConnectorError(str(error)) from error
        if not response["successful"]:
            raise ConnectorError(response["error"] or f"{action} failed")
        return response["data"]


def ask_each[Found](accounts: list[EmailAccount], ask: Callable[[EmailAccount], list[Found]]) -> tuple[list[Found], list[str]]:
    """What all accounts answer together, and the addresses that didn't. Raises only if none did."""
    found: list[Found] = []
    errors: dict[str, ConnectorError] = {}
    for account in accounts:
        try:
            found += ask(account)
        except ConnectorError as error:
            errors[account.address] = error
    if len(errors) == len(accounts):
        raise next(iter(errors.values()))
    return found, list(errors)


def ask_until_found[Found](accounts: list[EmailAccount], ask: Callable[[EmailAccount], Found]) -> Found:
    """For something that's in one of the accounts, and nobody knows which. An id from one means nothing in another."""
    error: ConnectorError | None = None
    for account in accounts:
        try:
            if found := ask(account):
                return found
        except ConnectorError as failed:
            error = failed
    raise error or ConnectorError("it's in none of the connected accounts")
