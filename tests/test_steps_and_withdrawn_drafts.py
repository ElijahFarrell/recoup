"""Guided steps go out and come back once, and a draft that can't be sent anymore can't be approved."""

from fastapi.testclient import TestClient

from recoup.api import create_app
from recoup.constants import EventKind
from recoup.events import load_events_after
from recoup.testing import make_case, reply, say, tool_call

STEP = {
    "title": "Ask Apple for a refund", "instructions": "Pick Request a refund.",
    "url": "https://reportaproblem.apple.com", "text_to_paste": "I didn't mean to renew.",
}
EMAIL = {"to_address": "a@b.example", "subject": "s", "body": "b"}


def kinds(database, case_id) -> list[str]:
    return [event["kind"] for event in load_events_after(database, case_id, 0)]


def test_a_step_is_shown_and_its_answer_reaches_the_agent_once(database, make_worker):
    worker = make_worker([tool_call("ask_user_to_do", STEP, "call_step"), reply("Do this one."), reply("Great.")])
    case_id = make_case(database, first_message="starz")
    worker.run_until_idle()
    client = TestClient(create_app(database))

    assert client.post(f"/cases/{case_id}/steps/call_step", json={"outcome": "done", "note": "they said 48h"}).status_code == 202
    assert client.post(f"/cases/{case_id}/steps/call_step", json={"outcome": "stuck"}).status_code == 409
    assert client.post(f"/cases/{case_id}/steps/nope", json={"outcome": "done"}).status_code == 404
    worker.run_until_idle()

    inputs = [str(m.content) for m in worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"] if m.type == "human"]
    assert sum("they said 48h" in text for text in inputs) == 1
    assert kinds(database, case_id).count(EventKind.STEP_FINISHED) == 1


def test_a_step_never_links_to_plain_http(database, make_worker):
    worker = make_worker([tool_call("ask_user_to_do", STEP | {"url": "http://apple.example"}, "call_step"), reply("ok")])
    case_id = make_case(database, first_message="starz")
    worker.run_until_idle()
    assert EventKind.STEP_SUGGESTED not in kinds(database, case_id)


def test_writing_to_a_case_withdraws_its_waiting_draft(database, connector, make_worker):
    worker = make_worker([tool_call("send_email", EMAIL, "call_1"), reply("I'll change it.")])
    case_id = make_case(database, first_message="dispute it")
    worker.run_until_idle()
    client = TestClient(create_app(database))
    [approval] = client.get(f"/cases/{case_id}/approvals").json()

    say(database, case_id, "wait, the amount is wrong")
    worker.run_until_idle()

    assert client.get(f"/cases/{case_id}/approvals").json() == []
    late = client.post(f"/approvals/{approval['id']}", json={"decision": "approve"})
    assert late.status_code == 409 and "withdrawn" in late.json()["detail"]
    assert EventKind.APPROVAL_REPLACED in kinds(database, case_id) and connector.sent == []


def test_an_approval_that_loses_the_race_is_not_silently_dropped(database, connector, make_worker):
    """The message was queued first, the approval second: the agent hears that nothing was sent."""
    worker = make_worker([tool_call("send_email", EMAIL, "call_1"), reply("Noted."), reply("Drafting again.")])
    case_id = make_case(database, first_message="dispute it")
    worker.run_until_idle()
    client = TestClient(create_app(database))
    [approval] = client.get(f"/cases/{case_id}/approvals").json()
    say(database, case_id, "one more thing")
    assert client.post(f"/approvals/{approval['id']}", json={"decision": "approve"}).status_code == 202
    worker.run_until_idle()

    last_input = [m for m in worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"] if m.type == "human"][-1]
    assert "It was not sent" in last_input.content and connector.sent == []
