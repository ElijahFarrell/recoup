"""The agent's browser: what it may do alone, what needs the user, and what a crash can't repeat."""

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from recoup.agent.browser_tools import FINAL_LABEL, MAX_BROWSER_CALLS_PER_TURN, MAX_PAGE_CHARS, _shorten, make_browser_tools, BROWSER_TOOL_NAMES
from recoup.api import create_app
from recoup.browser import NoPageOpen
from recoup.constants import AgentMode, EventKind
from recoup.events import load_events_after
from recoup.testing import FakeBrowser, FakePage, make_case, reply, tool_call

ACCOUNT, DONE = "https://streamly.example/account", "https://streamly.example/done"
FINAL = {"ref": "e2", "button": "Cancel plan", "site": "streamly.example", "what_happens": "Your plan ends on January 4."}
OPEN = tool_call("open_page", {"url": ACCOUNT}, "open_1")
PRESS = tool_call("press_final_button", FINAL, "press_1")


class PowerCut(BaseException):
    """The process dies: no `except Exception` runs, so nothing is marked failed."""


@pytest.fixture
def browser() -> FakeBrowser:
    account = FakePage(
        ACCOUNT, 'link "Plan details" [ref=e1]\nbutton "Cancel plan" [ref=e2]\ntextbox "Password" [ref=e3]\ntextbox "Reason" [ref=e4]',
        controls={"e1": "Plan details", "e2": "Cancel plan"}, leads_to={"e2": DONE}, secret_fields=frozenset({"e3"}),
    )
    return FakeBrowser([account, FakePage(DONE, "Your plan is cancelled.")])


@pytest.fixture
def run(database, browser, make_worker):
    """run(script, mode) → (worker, case_id, client) once the agent has nothing left to do."""

    def play(script, mode=AgentMode.AUTO):
        worker = make_worker(script, browser=browser)
        client = TestClient(create_app(database, browser=browser))
        case_id = make_case(database, first_message="cancel streamly")
        client.put(f"/cases/{case_id}/mode", json={"mode": mode})
        worker.run_until_idle()
        return worker, case_id, client

    return play


def results(database, case_id) -> dict[str, str]:
    events = load_events_after(database, case_id, 0)
    return {event["payload"]["tool_call_id"]: event["payload"]["content"] for event in events if event["kind"] == EventKind.TOOL_RESULT}


def decide(client, case_id, decision="approve") -> None:
    [approval] = client.get(f"/cases/{case_id}/approvals").json()
    client.post(f"/approvals/{approval['id']}", json={"decision": decision})


def test_the_final_button_waits_for_the_user(database, browser, run):
    worker, case_id, client = run([OPEN, tool_call("click", {"ref": "e2"}, "click_1"), PRESS, reply("Cancelled.")])
    assert browser.clicked == [] and "press_final_button" in results(database, case_id)["click_1"]
    decide(client, case_id)
    worker.run_until_idle()
    assert browser.clicked == ["Cancel plan"] and "Your plan is cancelled" in results(database, case_id)["press_1"]
    pressed = [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.BUTTON_PRESSED]
    assert pressed == [{"button": "Cancel plan", "site": "streamly.example", "what_happens": FINAL["what_happens"]}]


def test_a_rejected_button_is_not_pressed(browser, run):
    worker, case_id, client = run([OPEN, PRESS, reply("Okay, I left it.")])
    decide(client, case_id, "reject")
    worker.run_until_idle()
    assert browser.clicked == []


@pytest.mark.parametrize("wrong", [{"button": "Keep plan"}, {"site": "bank.example"}, {"ref": "e1"}])
def test_only_the_button_the_user_was_shown_is_pressed(database, browser, run, wrong):
    worker, case_id, client = run([OPEN, tool_call("press_final_button", FINAL | wrong, "press_1"), reply("Hm.")])
    decide(client, case_id)
    worker.run_until_idle()
    assert browser.clicked == [] and "not pressed" in results(database, case_id)["press_1"]


def test_a_crash_never_presses_a_button_twice(database, browser, run, monkeypatch):
    worker, case_id, client = run([OPEN, PRESS, reply("It was cancelled.")])
    decide(client, case_id)
    press = browser.click

    def press_then_die(*args):
        press(*args)
        raise PowerCut

    with monkeypatch.context() as patch, pytest.raises(PowerCut):
        patch.setattr(browser, "click", press_then_die)
        worker.run_until_idle()
    worker.run_until_idle()
    assert browser.clicked == ["Cancel plan"] and "may already have been pressed" in results(database, case_id)["press_1"]


def test_ask_mode_asks_before_opening_a_page(browser, run):
    worker, case_id, client = run([OPEN, reply("Opened.")], AgentMode.ASK)
    assert browser.current is None
    decide(client, case_id)
    worker.run_until_idle()
    assert browser.current.url == ACCOUNT


def test_full_access_presses_without_asking_but_never_types_a_password(database, browser, run):
    _, case_id, _ = run([OPEN, tool_call("fill_in", {"values": {"e3": "hunter2"}}, "fill_1"), PRESS, reply("Done.")], AgentMode.FULL_ACCESS)
    assert browser.clicked == ["Cancel plan"] and browser.typed == {}
    assert "hand_over_browser" in results(database, case_id)["fill_1"]


def test_browser_calls_made_together_run_one_at_a_time(database, browser, run):
    together = AIMessage(content="", tool_calls=[
        tool_call("fill_in", {"values": {"e4": "Too expensive"}}, "fill_1").tool_calls[0], tool_call("click", {"ref": "e1"}, "click_1").tool_calls[0],
    ])
    _, case_id, _ = run([OPEN, together, reply("Done.")])
    assert browser.typed == {"e4": "Too expensive"} and browser.clicked == []
    assert "one call at a time" in results(database, case_id)["click_1"]


def test_browsing_that_goes_nowhere_is_stopped(database, browser, run):
    looks = [tool_call("look_at_page", {}, f"look_{number}") for number in range(MAX_BROWSER_CALLS_PER_TURN)]
    _, case_id, _ = run([OPEN, *looks, reply("I'm stuck.")])
    assert "enough browsing" in results(database, case_id)[f"look_{MAX_BROWSER_CALLS_PER_TURN - 1}"]


def test_the_agent_leaves_the_browser_alone_while_the_user_has_it(database, run):
    hand_over = {"title": "Sign in", "instructions": "Then press Done."}
    _, case_id, _ = run([
        OPEN, tool_call("hand_over_browser", hand_over, "hand_1"), tool_call("hand_over_browser", hand_over, "hand_2"),
        tool_call("look_at_page", {}, "look_1"), reply("Your turn."),
    ])
    said = results(database, case_id)
    assert "user has the page now" in said["hand_2"] and "user has the page now" in said["look_1"]


def test_the_user_takes_over_and_the_browser_reopens_if_it_closed(database, browser, run, monkeypatch):
    _, case_id, client = run([OPEN, tool_call("hand_over_browser", {"title": "Sign in", "instructions": "Then press Done."}, "hand_1"), reply("Your turn.")])
    [step] = [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.STEP_SUGGESTED]
    assert step["in_browser"] and step["url"] == ACCOUNT

    def live_view_url(owner_id, case_id):
        if browser.current is None:
            raise NoPageOpen("closed")
        return "https://live.example"

    monkeypatch.setattr(browser, "live_view_url", live_view_url, raising=False)
    browser.current = None
    assert client.post(f"/cases/{case_id}/browser/view").status_code == 404
    assert client.post(f"/cases/{case_id}/browser/view?step_id=hand_1").json() == {"live_view_url": "https://live.example"}
    assert browser.current.url == ACCOUNT


@pytest.mark.parametrize("first_case_ends_with, second_gets_it", [([reply("All done.")], True), ([PRESS], False)])
def test_a_second_case_gets_the_browser_once_the_first_is_done_with_it(database, browser, run, first_case_ends_with, second_gets_it):
    _, first_id, _ = run([OPEN, *first_case_ends_with])
    _, second_id, _ = run([tool_call("open_page", {"url": DONE}, "open_2"), reply("Okay.")])
    assert browser.held_by == (second_id if second_gets_it else first_id)
    assert ("is using the browser" in results(database, second_id)["open_2"]) != second_gets_it


def test_without_a_key_there_is_no_browser(database):
    client = TestClient(create_app(database))
    assert client.get("/browser").json() == {"available": False, "has_logins": False}
    assert client.delete("/browser/logins").status_code == 503


def test_every_browser_tool_is_counted(browser):
    assert {tool.name for tool in make_browser_tools(browser)} == BROWSER_TOOL_NAMES


@pytest.mark.parametrize("label, is_final", [
    ("Cancel membership", True), ("Submit order", True), ("Place your order", True), ("Pay $12.99", True), ("Yes, end my trial", True),
    ("Start free trial", True), ("Request a refund", True), ("Confirm", True), ("Close my account", True),
    ("Next", False), ("Sign in", False), ("Search", False), ("Payment methods", False), ("Your orders", False),
    ("Manage subscriptions", False), ("Refund policy", False), ("Accept all cookies", False), ("Continue", False),
])
def test_which_buttons_sound_final(label, is_final):
    assert bool(FINAL_LABEL.search(label)) == is_final


def test_long_pages_are_cut_and_can_be_searched():
    page = "\n".join([f'link "Item {number}"' for number in range(2000)] + ['link "Cancel membership" [ref=e9]'])
    assert len(_shorten(page, "")) < MAX_PAGE_CHARS + 200 and "e9" not in _shorten(page, "")
    assert "e9" in _shorten(page, "cancel") and len(_shorten(page, "cancel")) < 200
