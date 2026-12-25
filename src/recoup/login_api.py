"""The login routes, and the check in front of every other route.

The check is a middleware, so a new route is closed until someone adds it to OPEN_PATHS.
"""

import asyncio
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from .constants import DEV_USER_ID, SignInProblem
from .db import Database
from .deletion import delete_account
from .login import Login, LoginFailed, LoginUnavailable
from .models import User
from .people import add_person, reads_reports

SESSION_COOKIE = "recoup_session"
ATTEMPT_COOKIE = "recoup_sign_in"
SESSION_SECONDS = 30 * 24 * 60 * 60
ATTEMPT_SECONDS = 10 * 60

# Slack signs what it sends to the last two (slack/api.py).
OPEN_PATHS = frozenset({"/health", "/auth/login", "/auth/callback", "/slack/events", "/slack/actions"})
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _current_user_id(request: Request) -> str:
    return request.state.user_id


CurrentUserId = Annotated[str, Depends(_current_user_id)]


def add_login(app: FastAPI, database: Database, login: Login | None, web_url: str, feedback_reader_email: str = "") -> None:
    """Without `login` (no WorkOS key), everyone is the dev user. That's for your own machine: the
    Vercel app refuses to start that way."""

    def set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
        response.set_cookie(name, value, max_age=max_age, httponly=True, secure=web_url.startswith("https://"), samesite="lax")

    @app.middleware("http")
    async def require_login(request: Request, call_next):
        origin = request.headers.get("origin")
        if login and request.method not in READ_METHODS and origin and origin != web_url:
            return JSONResponse({"detail": "this request came from another site"}, status_code=403)

        new_cookie = None
        if login is None:
            request.state.user_id = DEV_USER_ID
        elif request.url.path.removeprefix(request.scope.get("root_path", "")) not in OPEN_PATHS:
            try:
                session = await asyncio.to_thread(login.check, request.cookies.get(SESSION_COOKIE, ""))
            except LoginUnavailable:
                return JSONResponse({"detail": "signing in is unavailable right now"}, status_code=503)
            if session is None:
                return JSONResponse({"detail": "sign in first"}, status_code=401)
            request.state.user_id, new_cookie = session.user_id, session.new_cookie

        response = await call_next(request)
        if new_cookie and SESSION_COOKIE not in response.headers.get("set-cookie", ""):  # signing out clears it
            set_cookie(response, SESSION_COOKIE, new_cookie, SESSION_SECONDS)
        return response

    @app.get("/me")
    def me(user_id: CurrentUserId) -> dict[str, Any]:
        if login is None:
            return {"name": "", "email": "", "can_sign_out": False, "reads_reports": False}
        with database.transaction() as session:
            user = session.get(User, user_id)
            if user is None:  # deleted, but still signed in on another device
                raise HTTPException(401, "sign in first")
            return {
                "name": user.name, "email": user.email, "can_sign_out": True,
                "reads_reports": reads_reports(session, user_id, feedback_reader_email),
            }

    if login is None:
        return

    @app.get("/auth/login")
    def start_login(return_to: str = "/") -> Response:
        url, attempt = login.start(return_to if _is_our_page(return_to) else "/")
        response = RedirectResponse(url, status_code=302)
        set_cookie(response, ATTEMPT_COOKIE, attempt, ATTEMPT_SECONDS)
        return response

    @app.get("/auth/callback")
    def finish_login(request: Request, code: str = "", state: str = "") -> Response:
        try:
            person = login.finish(code=code, state=state, attempt=request.cookies.get(ATTEMPT_COOKIE, ""))
        except LoginFailed:
            return _back_to_sign_in(web_url, SignInProblem.FAILED)
        with database.transaction() as session:
            add_person(session, user_id=person.user_id, email=person.email, name=person.name)
        response = RedirectResponse(web_url + person.return_to, status_code=302)
        set_cookie(response, SESSION_COOKIE, person.cookie, SESSION_SECONDS)
        response.delete_cookie(ATTEMPT_COOKIE)
        return response

    @app.delete("/me")
    def remove_account(user_id: CurrentUserId, request: Request, response: Response) -> dict[str, str]:
        """Deletes everything. Returns where the browser should go next, like signing out."""
        with database.transaction() as session:
            delete_account(session, user_id)
        response.delete_cookie(SESSION_COOKIE)
        return {"url": login.sign_out_url(request.cookies[SESSION_COOKIE]) or web_url}

    @app.post("/auth/logout")
    def sign_out(request: Request, response: Response) -> dict[str, str]:
        """Returns where the browser should go next, to end the session at WorkOS too."""
        response.delete_cookie(SESSION_COOKIE)
        return {"url": login.sign_out_url(request.cookies[SESSION_COOKIE]) or web_url}


def _is_our_page(path: str) -> bool:
    """`//evil.com` and `/\\evil.com` are other sites to a browser."""
    return path.startswith("/") and not path.startswith(("//", "/\\")) and path.isprintable()


def _back_to_sign_in(web_url: str, problem: SignInProblem) -> Response:
    response = RedirectResponse(f"{web_url}/?{urlencode({'sign_in_problem': problem})}", status_code=302)
    response.delete_cookie(ATTEMPT_COOKIE)
    return response
