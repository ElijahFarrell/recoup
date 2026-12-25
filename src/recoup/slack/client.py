"""Everything Recoup asks of Slack. Nothing else imports Slack's SDK."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError, SlackClientError
from slack_sdk.http_retry.builtin_handlers import ConnectionErrorRetryHandler, RateLimitErrorRetryHandler
from slack_sdk.oauth import AuthorizeUrlGenerator
from slack_sdk.signature import SignatureVerifier

from ..files import MAX_FILE_BYTES, FileRejected

SCOPES = ["chat:write", "files:read", "im:history", "im:write", "reactions:write"]
CONNECTING_SECONDS = 10 * 60
CALL_TIMEOUT_SECONDS = 10
FILE_HOST = "https://files.slack.com/"

# Slack's words for "this person or workspace removed the app".
REMOVED_ERRORS = {"account_inactive", "channel_not_found", "invalid_auth", "not_authed", "token_revoked"}
TRY_LATER_ERRORS = {"ratelimited", "internal_error", "fatal_error", "service_unavailable", "request_timeout"}


class SlackError(RuntimeError):
    """Slack refused this one call. Asking again won't help."""


class SlackUnavailable(SlackError):
    """Slack is down or wants us to slow down. Asking again later may work."""


class SlackRemoved(SlackError):
    """The app was removed from this workspace, so nothing we send arrives any more."""


@dataclass(frozen=True)
class Installation:
    """What connecting gives us: who it is in Slack, and the token for writing to them."""

    team_id: str
    slack_user_id: str
    channel_id: str
    token: str


@dataclass(frozen=True)
class Message:
    # What a notification shows.
    text: str
    blocks: list[dict[str, Any]] = field(default_factory=list)


def _web_client(token: str | None = None) -> WebClient:
    handlers = [ConnectionErrorRetryHandler(max_retry_count=1), RateLimitErrorRetryHandler(max_retry_count=1)]
    return WebClient(token=token, timeout=CALL_TIMEOUT_SECONDS, retry_handlers=handlers)


class SlackApp:
    def __init__(
        self, *, client_id: str, client_secret: str, signing_secret: str, encryption_key: str, web_url: str,
        make_client: Callable[..., WebClient] = _web_client,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.verifier = SignatureVerifier(signing_secret)
        self.cipher = Fernet(encryption_key)
        self.redirect_url = f"{web_url}/api/slack/callback"
        self.make_client = make_client

    def is_from_slack(self, body: bytes, headers: Mapping[str, str]) -> bool:
        """Slack signs every request, and one older than five minutes doesn't count."""
        return self.verifier.is_valid_request(body, dict(headers))

    # ---------- connecting ----------

    def connect_url(self, user_id: str) -> str:
        """Where the user says yes. The sealed state ties the answer to them, so nobody can be
        tricked into connecting someone else's Slack."""
        state = self.cipher.encrypt(user_id.encode()).decode()
        return AuthorizeUrlGenerator(client_id=self.client_id, redirect_uri=self.redirect_url, scopes=SCOPES).generate(state)

    def finish_connecting(self, user_id: str, *, code: str, state: str) -> Installation:
        try:
            started_by = self.cipher.decrypt(state, ttl=CONNECTING_SECONDS).decode()
        except InvalidToken as error:
            raise SlackError("no one started connecting, or it took too long") from error
        if started_by != user_id:
            raise SlackError("someone else started connecting")
        answer = _call(
            self.make_client().oauth_v2_access,
            client_id=self.client_id, client_secret=self.client_secret, code=code, redirect_uri=self.redirect_url,
        )
        token, slack_user_id = answer["access_token"], answer["authed_user"]["id"]
        conversation = _call(self.make_client(token).conversations_open, users=slack_user_id)
        return Installation(answer["team"]["id"], slack_user_id, conversation["channel"]["id"], token)

    def seal(self, token: str) -> str:
        return self.cipher.encrypt(token.encode()).decode()

    def uninstall(self, sealed_token: str) -> None:
        _call(self._client(sealed_token).apps_uninstall, client_id=self.client_id, client_secret=self.client_secret)

    # ---------- talking ----------

    def post(self, sealed_token: str, channel_id: str, message: Message, *, thread_ts: str | None = None, also_in_channel: bool = False) -> str:
        """Returns the message's `ts`, which is its id."""
        return _call(
            self._client(sealed_token).chat_postMessage,
            channel=channel_id, text=message.text, blocks=message.blocks or None, thread_ts=thread_ts,
            reply_broadcast=also_in_channel and thread_ts is not None,
            # A preview would make Slack fetch links, and some of them come out of strangers' emails.
            unfurl_links=False, unfurl_media=False,
        )["ts"]

    def update(self, sealed_token: str, channel_id: str, ts: str, message: Message) -> None:
        _call(self._client(sealed_token).chat_update, channel=channel_id, ts=ts, text=message.text, blocks=message.blocks)

    def show_seen(self, sealed_token: str, channel_id: str, ts: str) -> None:
        _call(self._client(sealed_token).reactions_add, channel=channel_id, name="eyes", timestamp=ts)

    def download(self, sealed_token: str, file: Mapping[str, Any]) -> bytes:
        url = file.get("url_private_download") or file.get("url_private") or ""
        if not url.startswith(FILE_HOST):  # our token goes along, so nowhere else
            raise FileRejected("I can't open that file from Slack. Attach it in Recoup instead.")
        if file.get("size", 0) > MAX_FILE_BYTES:
            raise FileRejected("That file is over 4 MB. Try a smaller scan, or only the pages that matter.")
        try:
            answer = httpx.get(url, headers={"Authorization": f"Bearer {self._open(sealed_token)}"}, timeout=CALL_TIMEOUT_SECONDS)
        except httpx.HTTPError as error:
            raise SlackUnavailable(str(error)) from error
        if answer.status_code != httpx.codes.OK:
            raise SlackUnavailable(f"downloading a file gave {answer.status_code}")
        return answer.content

    def _client(self, sealed_token: str) -> WebClient:
        return self.make_client(self._open(sealed_token))

    def _open(self, sealed_token: str) -> str:
        try:
            return self.cipher.decrypt(sealed_token).decode()
        except InvalidToken as error:  # ENCRYPTION_KEY has changed, so they have to connect again
            raise SlackRemoved("this token was sealed with another key") from error


def _call(method: Callable[..., Any], **arguments: Any) -> Any:
    try:
        return method(**arguments)
    except SlackApiError as error:
        reason = error.response.get("error", "")
        if reason in REMOVED_ERRORS:
            raise SlackRemoved(reason) from error
        if reason in TRY_LATER_ERRORS or getattr(error.response, "status_code", 200) >= 500:
            raise SlackUnavailable(reason) from error
        raise SlackError(reason) from error
    except (SlackClientError, OSError) as error:
        raise SlackUnavailable(str(error)) from error
