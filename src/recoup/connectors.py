"""The user's connected accounts (Gmail, Outlook, Drive, Calendar), through Composio.

Composio holds the sign-ins and makes the calls. Recoup only has an API key and asks for a
call on behalf of one owner. There are exactly two ways through here:

- `read` runs an action from ReadAction, and `download` fetches a file one of them points to. They only look things up.
- `send_gmail` and `reply_gmail` send one email. Only the outbox relay calls them, after the user approved it.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Any

import httpx
from composio import Composio
from composio.exceptions import ComposioError
from composio_client import APIConnectionError, APIError, InternalServerError

from .constants import ConnectorName
from .files import MAX_FILE_BYTES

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
    def __init__(self, client: Composio) -> None:
        self.client = client

    # ---------- which accounts are connected ----------

    def connected(self, owner_id: str) -> frozenset[ConnectorName]:
        return frozenset(ConnectorName(account.toolkit.slug) for account in self._accounts(owner_id) if account.status == ACTIVE)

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

    def disconnect(self, owner_id: str, name: ConnectorName) -> None:
        for account in self._accounts(owner_id):
            if account.toolkit.slug == name:
                self.client.connected_accounts.delete(account.id, revoke_on_delete=True)

    def disconnect_all(self, owner_id: str) -> None:
        for account in self._accounts(owner_id):
            self.client.connected_accounts.delete(account.id, revoke_on_delete=True)

    def _accounts(self, owner_id: str) -> list[Any]:
        try:
            return self.client.connected_accounts.list(user_ids=[owner_id], toolkit_slugs=[name.value for name in ConnectorName]).items
        except (ComposioError, APIError) as error:
            raise ConnectorError(str(error)) from error

    # ---------- calls ----------

    def read(self, owner_id: str, action: ReadAction, arguments: Mapping[str, Any]) -> dict[str, Any]:
        return self._execute(owner_id, action.value, arguments)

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

    def send_gmail(self, owner_id: str, *, to_address: str, subject: str, body: str) -> dict[str, Any]:
        """Send one email from the owner's Gmail. Returns Gmail's record of it."""
        return self._execute(owner_id, SEND_GMAIL_ACTION, {"recipient_email": to_address, "subject": subject, "body": body})

    def reply_gmail(self, owner_id: str, *, thread_id: str, to_address: str, body: str) -> dict[str, Any]:
        """Send one email in a conversation. Gmail gives it that subject and quotes the last message."""
        return self._execute(owner_id, REPLY_GMAIL_ACTION, {"thread_id": thread_id, "recipient_email": to_address, "message_body": body})

    def _execute(self, owner_id: str, action: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        try:
            response = self.client.tools.execute(action, dict(arguments), user_id=owner_id)
        except (APIConnectionError, InternalServerError) as error:
            raise ConnectorOutcomeUnknown(str(error)) from error
        except (ComposioError, APIError) as error:
            raise ConnectorError(str(error)) from error
        if not response["successful"]:
            raise ConnectorError(response["error"] or f"{action} failed")
        return response["data"]
