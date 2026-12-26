"""Who gets in, and that nobody reaches anyone else's data. The route tests list the API's own
routes, so a new route is covered the day it's added."""

import re
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from workos.session import AuthenticateWithSessionCookieFailureReason as Failure

import recoup.inbox
import recoup.login
from recoup.api import create_app
from recoup.config import get_settings
from recoup.login import LoginFailed, LoginUnavailable, Session, SignedIn, WorkOSLogin
from recoup.login_api import OPEN_PATHS, SESSION_COOKIE
from recoup.models import Approval, Case, Finding, InboxItem, RememberedFact
from recoup.people import add_person, personal_workspace_id

ALEX, BLAIR = "user_alex", "user_blair"
WEB_URL = get_settings().web_url


class FakeLogin:
    """The cookie is simply the user's id. "expired:<id>" is a session that needs renewing."""

    def start(self, return_to):
        return "https://workos.test/authorize", return_to

    def finish(self, *, code, state, attempt):
        return SignedIn(user_id=code, email=f"{code}@test", name=code, cookie=code, return_to=attempt)

    def check(self, cookie):
        if cookie == "outage":
            raise LoginUnavailable
        user_id = cookie.removeprefix("expired:")
        return Session(user_id, new_cookie=user_id if user_id != cookie else None) if user_id else None

    def sign_out_url(self, cookie):
        return "https://workos.test/logout"


@pytest.fixture
def app(database):
    with database.transaction() as session:
        for user_id in (ALEX, BLAIR):
            add_person(session, user_id=user_id, email=f"{user_id}@test", name=user_id)
    return create_app(database, login=FakeLogin(), browser=object())  # a browser nobody should get to use


def as_user(app, cookie: str) -> TestClient:
    return TestClient(app, cookies={SESSION_COOKIE: cookie}, follow_redirects=False)


def all_routes(app) -> list[tuple[str, str]]:
    return [(method.upper(), path) for path, methods in app.openapi()["paths"].items() for method in methods]


def test_every_route_but_the_login_itself_needs_a_session(app):
    stranger = TestClient(app, follow_redirects=False)
    routes = [*all_routes(app), ("GET", "/docs"), ("GET", "/openapi.json"), ("GET", "/no-such-route")]
    assert len(routes) > 20
    open_routes = {path for method, path in routes if stranger.request(method, path).status_code != 401}
    assert open_routes == OPEN_PATHS


def test_nobody_reaches_someone_elses_data(app, database):
    alex, blair = as_user(app, ALEX), as_user(app, BLAIR)
    file_id = alex.post("/files", params={"name": "bill.txt"}, content=b"private").json()["id"]
    case_id = alex.post("/cases", json={"title": "Private", "details": "my bill", "file_ids": [file_id]}).json()["id"]
    with database.transaction() as session:
        session.add(Approval(id="apr_alex", case_id=case_id, interrupt_id="i1"))
        session.add(Finding(
            id="find_alex", owner_id=ALEX, merchant_key="m", merchant="M", case_type="general", title="t", reason="r",
            message_id="1", thread_id="1", received_at="now",
        ))
        session.add(RememberedFact(id="fact_alex", workspace_id=personal_workspace_id(ALEX), text="Your insurer is BlueCross.", can_change=True))
    ids = {"case_id": case_id, "file_id": file_id, "approval_id": "apr_alex", "finding_id": "find_alex", "fact_id": "fact_alex", "step_id": "step", "name": "gmail",
           "event_seq": "1", "report_id": "fb_alex"}
    bodies = {
        "/cases/{case_id}/inputs": {"text": "send it"}, "/cases/{case_id}/mode": {"mode": "full_access"}, "/approvals/{approval_id}": {"decision": "approve"},
        "/cases/{case_id}/steps/{step_id}": {"outcome": "done"}, "/cases/{case_id}/steps/{step_id}/sign-in": {"password": "x"}, "/findings/{finding_id}": {"decision": "open"},
        "/memory/{fact_id}": {"text": "x", "can_change": False}, "/cases/{case_id}/feedback/{event_seq}": {"rating": "down"},
    }
    # Playbooks are named by kind, not id: everyone has their own (tests/test_playbooks.py).
    # Deleting is silent about files that aren't yours; the file is checked below. Connector names aren't ids.
    not_by_id = {("DELETE", "/files/{file_id}"), ("POST", "/connectors/{name}/connect"), ("DELETE", "/connectors/{name}"), ("PUT", "/connectors/{name}/default"),
                 ("PUT", "/playbooks/{case_type}"), ("DELETE", "/playbooks/{case_type}")}
    by_id = [(method, path) for method, path in all_routes(app) if "{" in path and (method, path) not in not_by_id]
    assert len(by_id) >= 9
    for method, path in by_id:
        url = re.sub(r"{(\w+)}", lambda match: ids[match[1]], path)
        assert blair.request(method, url, json=bodies.get(path)).status_code == 404, (method, path)

    assert blair.get("/cases").json() == []
    assert blair.get("/findings").json() == []
    assert blair.get("/memory").json() == []
    assert blair.post("/cases", json={"title": "Mine", "details": "x", "file_ids": [file_id]}).status_code == 404
    blair.delete(f"/files/{file_id}")
    assert alex.get(f"/files/{file_id}").content == b"private"
    assert [case["id"] for case in alex.get("/cases").json()] == [case_id]


def test_a_case_records_who_opened_it_and_who_decided(app, database):
    alex = as_user(app, ALEX)
    case_id = alex.post("/cases", json={"title": "Mine", "details": "my bill"}).json()["id"]
    with database.transaction() as session:
        session.add(Approval(id="apr_alex", case_id=case_id, interrupt_id="i1"))
    assert alex.post("/approvals/apr_alex", json={"decision": "approve"}).status_code == 202
    with database.transaction() as session:
        case = session.get_one(Case, case_id)
        assert (case.owner_id, case.workspace_id) == (ALEX, personal_workspace_id(ALEX))
        assert session.get_one(Approval, "apr_alex").decided_by == ALEX
        assert {item.author_id for item in session.query(InboxItem)} == {ALEX}


def test_signing_in_makes_a_person_and_lands_where_they_were_going(app):
    client = TestClient(app, follow_redirects=False, base_url=WEB_URL)
    assert client.get("/auth/login", params={"return_to": "/cases/case_1"}).status_code == 302
    done = client.get("/auth/callback", params={"code": "user_new", "state": "s"})
    assert done.headers["location"] == f"{WEB_URL}/cases/case_1"
    assert "HttpOnly" in done.headers["set-cookie"] and "SameSite=lax" in done.headers["set-cookie"]
    assert client.get("/me").json() == {"name": "user_new", "email": "user_new@test", "can_sign_out": True, "reads_reports": False}


@pytest.mark.parametrize("elsewhere", ["https://evil.test", "//evil.test", "/\\evil.test", "/\t/evil.test"])
def test_signing_in_never_sends_you_to_another_site(app, elsewhere):
    client = TestClient(app, follow_redirects=False, base_url=WEB_URL)
    client.get("/auth/login", params={"return_to": elsewhere})
    assert client.get("/auth/callback", params={"code": ALEX, "state": "s"}).headers["location"] == f"{WEB_URL}/"


def test_a_renewed_session_reaches_the_browser_even_from_a_file_or_a_stream(app):
    alex = as_user(app, ALEX)
    file_id = alex.post("/files", params={"name": "a.txt"}, content=b"a").json()["id"]
    case_id = alex.post("/cases", json={"title": "Mine"}).json()["id"]
    for path in ("/cases", f"/files/{file_id}", f"/cases/{case_id}/events?follow=false"):
        assert f"{SESSION_COOKIE}={ALEX}" in as_user(app, f"expired:{ALEX}").get(path).headers["set-cookie"]


def test_signing_out_clears_the_cookie_even_when_the_session_was_just_renewed(app):
    response = as_user(app, f"expired:{ALEX}").post("/auth/logout")
    assert response.json() == {"url": "https://workos.test/logout"}
    assert response.headers.get_list("set-cookie") == [f'{SESSION_COOKIE}=""; expires={response.headers["set-cookie"].split("expires=")[1]}']


def test_an_outage_at_workos_does_not_look_like_being_signed_out(app):
    assert as_user(app, "outage").get("/cases").status_code == 503


def test_another_site_cannot_act_as_you(app):
    alex = as_user(app, ALEX)
    assert alex.post("/cases", json={"title": "x"}, headers={"Origin": "https://evil.test"}).status_code == 403
    assert alex.post("/cases", json={"title": "x"}, headers={"Origin": WEB_URL}).status_code == 201


def test_a_person_can_only_start_so_many_runs_a_day(app, monkeypatch):
    monkeypatch.setattr(recoup.inbox, "MAX_INPUTS_PER_DAY", 2)
    alex = as_user(app, ALEX)
    statuses = [alex.post("/cases", json={"title": "x", "details": "y"}).status_code for _ in range(3)]
    assert statuses == [201, 201, 429]
    assert as_user(app, BLAIR).post("/cases", json={"title": "x", "details": "y"}).status_code == 201


def test_pretend_emails_do_not_exist_once_there_is_a_login(app, database):
    assert "/webhooks/email" not in app.openapi()["paths"]
    assert "/webhooks/email" in create_app(database).openapi()["paths"]


# ---------- the WorkOS side ----------


class FakeSession:
    """What WorkOS's library says about a cookie."""

    def __init__(self, first, renewed=None, email="alex@test"):
        self.session_data = "cookie"
        self.user = {"id": ALEX, "email": email}
        self.first, self.renewed = first, renewed

    def authenticate(self):
        return self._result(self.first)

    def refresh(self):
        if self.renewed is None:
            self.session_data = "new cookie"
        return self._result(self.renewed)

    def _result(self, failure):
        return SimpleNamespace(authenticated=failure is None, reason=failure, user=self.user if failure is None else None)


def workos_login(workos_session=None) -> WorkOSLogin:
    client = SimpleNamespace(user_management=SimpleNamespace(
        load_sealed_session=lambda **_: workos_session,
        get_authorization_url_with_pkce=lambda **_: {"url": "https://workos.test", "state": "right", "code_verifier": "v"},
    ))
    return WorkOSLogin(client, cookie_key=Fernet.generate_key().decode(), web_url=WEB_URL)


def test_a_session_is_renewed_when_its_token_ran_out():
    assert workos_login(FakeSession(None)).check("cookie") == Session(ALEX)
    assert workos_login(FakeSession(Failure.INVALID_JWT)).check("cookie") == Session(ALEX, new_cookie="new cookie")


def test_a_session_that_ended_or_was_never_real_is_refused():
    assert workos_login(FakeSession(Failure.INVALID_JWT, renewed=Failure.REFRESH_DENIED)).check("cookie") is None
    assert workos_login(FakeSession(Failure.INVALID_SESSION_COOKIE)).check("cookie") is None


def test_an_email_nobody_verified_does_not_get_in():
    """Otherwise anyone could sign up with the address of someone who has no spending limit."""
    login = workos_login()
    login.client.user_management.authenticate_with_code_pkce = lambda **_: SimpleNamespace(user=SimpleNamespace(id=ALEX, email="alex@test", email_verified=False))
    with pytest.raises(LoginFailed):
        login.finish(code="code", state="right", attempt=login.start("/")[1])


def test_no_answer_from_workos_is_not_a_no():
    with pytest.raises(LoginUnavailable):
        workos_login(FakeSession(Failure.INVALID_JWT, renewed=Failure.REFRESH_NETWORK_ERROR)).check("cookie")


@pytest.mark.parametrize(("state", "keep_cookie"), [("wrong", True), ("", True), ("right", False)])
def test_only_the_browser_that_started_a_sign_in_can_finish_it(state, keep_cookie):
    login = workos_login()
    _, attempt = login.start("/")
    with pytest.raises(LoginFailed):
        login.finish(code="code", state=state, attempt=attempt if keep_cookie else "")
