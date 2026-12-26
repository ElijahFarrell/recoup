"""The sign-in card: the password reaches the website and nothing else, and only the site the user was shown."""

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from recoup.api import create_app
from recoup.browser import BrowserOutcomeUnknown, KernelBrowser
from recoup.constants import InputKind, InputSource, LoginAsk, SignInStatus, SiteSource
from recoup.db import Base
from recoup.events import load_events_after
from recoup.inbox import enqueue_input
from recoup.login_form import Credentials
from recoup.steps import open_steps
from recoup.testing import FakeBrowser, FakePage, FakeWebSearch, make_case, reply, tool_call

LOGIN, CODE, ACCOUNT = "https://streamly.example/login", "https://streamly.example/code", "https://streamly.example/account"
PASSWORD, ONE_TIME_CODE = "hunter2-Correct-Horse", "731946"
TYPED = {"username": "maya@home.example", "password": PASSWORD}
OPEN = tool_call("open_page", {"url": LOGIN}, "open_1")
HAND_OVER = tool_call("hand_over_browser", {"title": "Sign in to Streamly", "instructions": "Then I can cancel your plan."}, "hand_1")


@pytest.fixture
def browser() -> FakeBrowser:
    return FakeBrowser([
        FakePage(LOGIN, 'textbox "Email" [ref=e1]', asks_for=LoginAsk.LOGIN, accepts=Credentials(**TYPED), lets_in_to=ACCOUNT),
        FakePage(CODE, 'textbox "Code" [ref=e1]', asks_for=LoginAsk.CODE, accepts=Credentials(code=ONE_TIME_CODE), lets_in_to=ACCOUNT),
        FakePage(ACCOUNT, "Your account"),
    ])


@pytest.fixture
def hand_over(database, browser, make_worker):
    """hand_over(...) → (case_id, client, worker), with the card up."""

    def play(first_message="cancel my plan", before=(OPEN,), email=None, web_search=None):
        worker = make_worker([*before, HAND_OVER, reply("Your turn."), reply("Thanks, I'm in.")], browser=browser, web_search=web_search)
        case_id = make_case(database, first_message=first_message)
        if email:
            with database.transaction() as session:
                enqueue_input(session, case_id, InputKind.EMAIL_RECEIVED, email, source=InputSource.EMAIL)
        worker.run_until_idle()
        return case_id, TestClient(create_app(database, browser=browser)), worker

    return play


def card(database, case_id) -> dict:
    with database.transaction() as session:
        [step] = open_steps(session, case_id)
        return step.payload


def sign_in(client, case_id, step_id="hand_1", **typed):
    return client.post(f"/cases/{case_id}/steps/{step_id}/sign-in", json=typed or TYPED)


def everything_stored(database) -> str:
    with database.transaction() as session:
        return json.dumps([[str(value) for value in row] for table in Base.metadata.sorted_tables for row in session.execute(select(table))])


def test_the_user_signs_in_and_the_password_is_nowhere(database, browser, hand_over):
    case_id, client, worker = hand_over()
    assert card(database, case_id)["sign_in"] == {"site": "streamly.example", "asks_for": LoginAsk.LOGIN, "site_from": None}
    assert sign_in(client, case_id).json() == {"status": SignInStatus.SIGNED_IN}
    assert browser.current.url == ACCOUNT
    worker.run_until_idle()
    assert load_events_after(database, case_id, 0)[-2]["payload"]["text"] == "Thanks, I'm in."
    assert PASSWORD not in everything_stored(database) and PASSWORD not in repr(Credentials(**TYPED))
    assert sign_in(client, case_id).status_code == 409


def test_a_wrong_password_leaves_the_card_up(database, hand_over):
    case_id, client, _ = hand_over()
    assert sign_in(client, case_id, username="maya@home.example", password="wrong").json() == {"status": SignInStatus.REJECTED}
    assert card(database, case_id)["step_id"] == "hand_1"


def test_a_code_gets_its_own_card_without_the_agent(database, browser, hand_over):
    browser.pages[LOGIN] = replace(browser.pages[LOGIN], lets_in_to=CODE)
    case_id, client, worker = hand_over()
    assert sign_in(client, case_id).json() == {"status": SignInStatus.ASKED_AGAIN}
    second = card(database, case_id)
    assert second["sign_in"]["asks_for"] == LoginAsk.CODE and second["title"] == "Enter the code from streamly.example"
    assert not worker.run_once()
    assert sign_in(client, case_id, second["step_id"], code="000000").json() == {"status": SignInStatus.REJECTED}
    assert sign_in(client, case_id, second["step_id"], code=ONE_TIME_CODE).json() == {"status": SignInStatus.SIGNED_IN}
    assert ONE_TIME_CODE not in everything_stored(database)


def test_a_page_that_moved_to_another_site_gets_nothing_until_the_user_has_seen_that_site(database, browser, hand_over):
    case_id, client, _ = hand_over()
    other = browser.pages["https://streamly-login.example/"] = FakePage(
        "https://streamly-login.example/", "", asks_for=LoginAsk.LOGIN, accepts=Credentials(**TYPED), lets_in_to=ACCOUNT
    )
    browser.current = other
    assert sign_in(client, case_id).json() == {"status": SignInStatus.ASKED_AGAIN}
    assert browser.current is other and card(database, case_id)["sign_in"]["site"] == "streamly-login.example"


def test_a_page_without_a_login_form_is_left_alone(database, browser, hand_over):
    case_id, client, _ = hand_over()
    browser.current = browser.pages[ACCOUNT]
    assert sign_in(client, case_id).json() == {"status": SignInStatus.NO_FORM}
    assert card(database, case_id)["step_id"] == "hand_1"


def test_a_closed_browser_opens_again(browser, hand_over):
    case_id, client, _ = hand_over()
    browser.close("dev")
    assert sign_in(client, case_id).json() == {"status": SignInStatus.SIGNED_IN}


def test_other_people_and_other_steps_have_no_sign_in(database, browser, hand_over):
    browser.pages[LOGIN] = replace(browser.pages[LOGIN], asks_for=None)  # a page where the user has to do something else
    case_id, client, _ = hand_over()
    assert "sign_in" not in card(database, case_id)
    assert sign_in(client, case_id).status_code == 404
    assert sign_in(client, "someone-elses-case").status_code == 404


def test_an_answer_that_is_too_long_is_not_quoted_back(hand_over):
    case_id, client, _ = hand_over()
    response = sign_in(client, case_id, username="maya", password=PASSWORD * 100)
    assert response.status_code == 422 and PASSWORD not in response.text


SEARCH = tool_call("search_web", {"question": "Where do I cancel Streamly?"}, "search_1")
FOUND = FakeWebSearch("Sign in at https://www.streamly.example/cancel")
EMAIL = {"from_address": "a@b.example", "subject": "Act now", "body": "Go to https://login.streamly.example/verify"}


@pytest.mark.parametrize("given, source", [
    ({}, None),
    ({"email": EMAIL}, SiteSource.EMAIL),
    ({"before": (SEARCH, OPEN), "web_search": FOUND}, SiteSource.WEB),
    ({"before": (SEARCH, OPEN), "web_search": FOUND, "first_message": "cancel my plan on streamly.example"}, None),
])
def test_the_card_says_when_the_site_is_from_an_email_or_a_search(database, hand_over, given, source):
    case_id, _, _ = hand_over(**given)
    assert card(database, case_id)["sign_in"]["site_from"] == source


class FailingKernel:
    """Answers every script with an error that quotes the script."""

    def __init__(self, response) -> None:
        self.browsers = self.playwright = self
        self.response = response

    def with_options(self, **_options):
        return self

    def retrieve(self, _name):
        return type("Session", (), {"tags": {"case": "c"}, "session_id": "s"})

    def execute(self, _session_id, *, code, timeout_sec):
        return type("Response", (), self.response(code))


@pytest.mark.parametrize("response", [
    lambda code: {"success": False, "error": f"locator.fill: {code}", "result": None},
    lambda code: {"success": True, "error": None, "result": {"failed": True}},
])
def test_an_error_while_typing_never_quotes_the_password(response):
    browser = KernelBrowser(FailingKernel(response))
    with pytest.raises(BrowserOutcomeUnknown) as error:
        browser.sign_in("dev", "c", "streamly.example", Credentials(**TYPED))
    assert PASSWORD not in str(error.value) and error.value.__cause__ is None
