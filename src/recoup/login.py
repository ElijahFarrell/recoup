"""Signing in with WorkOS.

WorkOS checks who someone is. We keep the result in one encrypted cookie that page scripts can't
read, and check it on every request. It holds an access token that lasts five minutes and a refresh
token. When the first has run out, the second gets a new pair, so a session ended at WorkOS is over
here within five minutes.

Requests that arrive together may all renew the same session. WorkOS accepts that.
"""

from dataclasses import dataclass
from typing import Any, Protocol

from jwt.exceptions import PyJWKClientConnectionError
from workos import WorkOSClient, WorkOSError
from workos.session import AuthenticateWithSessionCookieFailureReason as Failure
from workos.session import seal_data, seal_session_from_auth_response, unseal_data

RETRY_LATER = {Failure.REFRESH_NETWORK_ERROR}


class NotInvited(Exception):
    pass


class LoginFailed(Exception):
    """The answer from WorkOS doesn't belong to a sign-in this browser started, or it ran out."""


class LoginUnavailable(Exception):
    """WorkOS can't be reached. The session may be fine, so don't sign the person out."""


@dataclass(frozen=True)
class SignedIn:
    user_id: str
    email: str
    name: str
    cookie: str
    return_to: str


@dataclass(frozen=True)
class Session:
    user_id: str
    # Set when the session was renewed: the browser has to get the new cookie.
    new_cookie: str | None = None


class Login(Protocol):
    def start(self, return_to: str) -> tuple[str, str]: ...
    def finish(self, *, code: str, state: str, attempt: str) -> SignedIn: ...
    def check(self, cookie: str) -> Session | None: ...
    def sign_out_url(self, cookie: str) -> str | None: ...


class WorkOSLogin:
    def __init__(self, client: WorkOSClient, *, cookie_key: str, invited_emails: frozenset[str], web_url: str) -> None:
        self.client = client
        self.cookie_key = cookie_key
        self.invited_emails = invited_emails
        self.web_url = web_url

    def start(self, return_to: str) -> tuple[str, str]:
        """Where to send the browser, and a sealed note for it to bring back. Only the browser that
        started a sign-in can finish it, so nobody can be tricked into someone else's account."""
        request = self.client.user_management.get_authorization_url_with_pkce(
            provider="authkit", redirect_uri=f"{self.web_url}/api/auth/callback"
        )
        attempt = {"state": request["state"], "code_verifier": request["code_verifier"], "return_to": return_to}
        return request["url"], seal_data(attempt, self.cookie_key)

    def finish(self, *, code: str, state: str, attempt: str) -> SignedIn:
        try:
            started = unseal_data(attempt, self.cookie_key)
        except Exception as error:  # a missing, old or altered cookie
            raise LoginFailed("no sign-in was started here") from error
        if not state or state != started["state"]:
            raise LoginFailed("this answer belongs to another sign-in")
        try:
            answer = self.client.user_management.authenticate_with_code_pkce(code=code, code_verifier=started["code_verifier"])
        except WorkOSError as error:
            raise LoginFailed(str(error)) from error
        user = answer.user
        if not user.email_verified or not self._is_invited(user.email):
            raise NotInvited(user.id)
        return SignedIn(
            user_id=user.id,
            email=user.email,
            name=" ".join(part for part in (user.first_name, user.last_name) if part),
            cookie=seal_session_from_auth_response(
                access_token=answer.access_token, refresh_token=answer.refresh_token, user=user.to_dict(), cookie_password=self.cookie_key
            ),
            return_to=started["return_to"],
        )

    def check(self, cookie: str) -> Session | None:
        """Who sent this request. None: nobody we know."""
        session = self._load(cookie)
        try:
            result = session.authenticate()
            if not result.authenticated and result.reason == Failure.INVALID_JWT:
                result = session.refresh()  # normal: the access token lasts five minutes
        except (PyJWKClientConnectionError, OSError) as error:
            raise LoginUnavailable from error
        if not result.authenticated:
            if result.reason in RETRY_LATER:
                raise LoginUnavailable
            return None
        user: dict[str, Any] = result.user or {}
        # Checked every time, so taking someone off the list locks them out at once.
        if "id" not in user or not self._is_invited(user["email"]):
            return None
        return Session(user["id"], new_cookie=session.session_data if session.session_data != cookie else None)

    def sign_out_url(self, cookie: str) -> str | None:
        """Where WorkOS ends its own session. Without that, signing in again would need no password."""
        session = self._load(cookie)
        try:
            if not session.authenticate().authenticated:
                session.refresh()
            return session.get_logout_url(return_to=self.web_url)
        except (ValueError, PyJWKClientConnectionError, OSError):
            return None  # already over

    def _load(self, cookie: str):
        return self.client.user_management.load_sealed_session(session_data=cookie, cookie_password=self.cookie_key)

    def _is_invited(self, email: str) -> bool:
        return email.lower() in self.invited_emails
