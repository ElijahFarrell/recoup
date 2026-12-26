"""The sign-in card: the user gives Recoup a password once, and Recoup types it into the website.

The card is a guided step with `sign_in` in it: which site, what it asks for, and where the agent has
the site from. The site is what the browser's address bar says, never what the agent says.

A password lives in one request. It goes from the user to their browser at Kernel, and never into the
database, the event log or the agent's conversation. The agent only hears that the step is done.
"""

from typing import Any
from uuid import NAMESPACE_OID, uuid5

from sqlalchemy.orm import Session

from .browser import KernelBrowser, NoPageOpen
from .constants import InputSource, LoginAsk, SignInStatus, SiteSource, StepOutcome
from .db import Database
from .login_form import Credentials, LoginForm
from .models import Event
from .steps import StepAlreadyFinished, UnknownStep, close_steps, finish_step, open_steps, suggest_step


def sign_in_step(step: dict[str, Any], form: LoginForm, site_from: SiteSource | None) -> dict[str, Any]:
    return {**step, "sign_in": {"site": form.site, "asks_for": form.asks_for, "site_from": site_from}}


def sign_in(
    database: Database, browser: KernelBrowser, *, case_id: str, owner_id: str, step_id: str, credentials: Credentials,
    source: InputSource, author_id: str,
) -> SignInStatus:
    with database.transaction() as session:
        step = _open_sign_in(session, case_id, step_id).payload
    asked = step["sign_in"]
    try:
        attempt = browser.sign_in(owner_id, case_id, asked["site"], credentials)
    except NoPageOpen:
        # It closed while the user was away.
        browser.open(owner_id, case_id, step["url"])
        attempt = browser.sign_in(owner_id, case_id, asked["site"], credentials)

    form = attempt.form
    if form is None and not attempt.was_typed:
        return SignInStatus.NO_FORM
    if form is None:
        with database.transaction() as session:
            finish_step(session, case_id=case_id, step_id=step_id, outcome=StepOutcome.DONE, note=None, source=source, author_id=author_id)
        return SignInStatus.SIGNED_IN
    wants_code = form.asks_for == LoginAsk.CODE
    if attempt.was_typed and form.site == asked["site"] and wants_code == (asked["asks_for"] == LoginAsk.CODE):
        return SignInStatus.REJECTED
    with database.transaction() as session:
        _ask_again(session, case_id, _open_sign_in(session, case_id, step_id), form)
    return SignInStatus.ASKED_AGAIN


def _open_sign_in(session: Session, case_id: str, step_id: str) -> Event:
    step = next((step for step in open_steps(session, case_id) if step.payload["step_id"] == step_id), None)
    if step is None:
        raise StepAlreadyFinished(step_id)
    if not step.payload.get("sign_in"):
        raise UnknownStep(step_id)
    return step


def _ask_again(session: Session, case_id: str, step: Event, form: LoginForm) -> None:
    """Put a card for the page's next question in this one's place. The agent isn't part of it. The address
    stays the login page's: that's where to start over, and a later one could have what was typed in it."""
    asked = step.payload["sign_in"]
    title = f"Enter the code from {form.site}" if form.asks_for == LoginAsk.CODE else f"Sign in to {form.site}"
    # A new site was reached through the old one, so a doubt about the old one stays.
    next_id = uuid5(NAMESPACE_OID, step.payload["step_id"]).hex  # the same one, if two requests get here
    next_step = sign_in_step({**step.payload, "step_id": next_id, "title": title}, form, asked["site_from"])
    close_steps(session, case_id, [step])
    suggest_step(session, case_id=case_id, step_id=next_id, step=next_step, claim=None)
