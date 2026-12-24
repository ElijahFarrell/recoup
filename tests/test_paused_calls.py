"""An approval pauses one call. What the agent did next to it happens, shows, and is remembered."""

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

import recoup.agent.tools
import recoup.worker
from recoup.agent.graph import BILL_AUDITOR, READER
from recoup.api import create_app
from recoup.constants import EventKind
from recoup.events import load_events_after
from recoup.testing import make_case, reply, tool_call

EMAIL = {"to_address": "help@gym.example", "subject": "Refund", "body": "Please refund $49."}
OTHER_EMAIL = {"to_address": "bank@bank.example", "subject": "Dispute", "body": "Please reverse $49."}
STEP = {"title": "Cancel the gym", "instructions": "Click cancel."}


class PowerCut(BaseException):
    """The process dies: no `except Exception` runs, so nothing is marked failed."""


def together(*calls: AIMessage) -> AIMessage:
    return AIMessage(content="", tool_calls=[call.tool_calls[0] for call in calls])


STEP_AND_EMAIL = together(tool_call("ask_user_to_do", STEP, "step_1"), tool_call("send_email", EMAIL, "email_1"))
TWO_EMAILS = together(tool_call("send_email", EMAIL, "email_1"), tool_call("send_email", OTHER_EMAIL, "email_2"))


def kinds(database, case_id) -> list[str]:
    return [event["kind"] for event in load_events_after(database, case_id, 0)]


def pending(client, case_id) -> list[dict]:
    return client.get(f"/cases/{case_id}/approvals").json()


def decide(client, approval: dict, decision: str = "approve") -> None:
    assert client.post(f"/approvals/{approval['id']}", json={"decision": decision}).status_code == 202


def conversation(worker, case_id) -> str:
    return "\n".join(str(message.content) for message in worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"])


@pytest.fixture
def client(database):
    return TestClient(create_app(database))


def test_a_step_next_to_a_draft_shows_before_the_approval(database, connector, make_worker, client):
    worker = make_worker([STEP_AND_EMAIL, reply("Sent.")])
    case_id = make_case(database, first_message="gym")
    worker.run_until_idle()
    assert EventKind.STEP_SUGGESTED in kinds(database, case_id) and connector.sent == []
    [draft] = pending(client, case_id)
    decide(client, draft)
    worker.run_until_idle()
    assert len(connector.sent) == 1 and kinds(database, case_id).count(EventKind.STEP_SUGGESTED) == 1


@pytest.mark.parametrize("finish_draft", [
    lambda client, case_id: decide(client, pending(client, case_id)[0]),
    lambda client, case_id: client.post(f"/cases/{case_id}/inputs", json={"text": "make it shorter"}),
])
def test_answering_the_step_leaves_the_draft_waiting(database, make_worker, client, finish_draft):
    worker = make_worker([STEP_AND_EMAIL, reply("Ok."), reply("Good that it's cancelled.")])
    case_id = make_case(database, first_message="gym")
    worker.run_until_idle()
    client.post(f"/cases/{case_id}/steps/step_1", json={"outcome": "done", "note": "ref 881"})
    worker.run_until_idle()
    assert len(pending(client, case_id)) == 1 and "ref 881" not in conversation(worker, case_id)

    finish_draft(client, case_id)
    worker.run_until_idle()
    assert "ref 881" in conversation(worker, case_id)


def test_a_step_answered_while_the_run_is_still_going_waits_too(database, monkeypatch, make_worker, client):
    """The user is quick: the answer is queued before the draft next to it is recorded."""
    worker = make_worker([STEP_AND_EMAIL, reply("Sent.")])
    case_id = make_case(database, first_message="gym")
    record_interrupt = recoup.runner.record_interrupt

    def answer_first(session, *args):
        recoup.steps.finish_step(session, case_id=case_id, step_id="step_1", outcome="done", note=None, source="web", author_id="dev-user")
        return record_interrupt(session, *args)

    monkeypatch.setattr(recoup.runner, "record_interrupt", answer_first)
    worker.run_until_idle()
    assert len(pending(client, case_id)) == 1


def test_after_a_new_message_the_agent_still_knows_the_step_was_shown(database, make_worker, client):
    worker = make_worker([STEP_AND_EMAIL, reply("Ok.")])
    case_id = make_case(database, first_message="gym")
    worker.run_until_idle()
    client.post(f"/cases/{case_id}/inputs", json={"text": "make it shorter"})
    worker.run_until_idle()
    said = conversation(worker, case_id)
    assert "The user can see the step now" in said and said.count("did not complete") == 1


def test_two_drafts_are_decided_one_by_one(database, connector, make_worker, client):
    worker = make_worker([TWO_EMAILS, reply("Done.")])
    case_id = make_case(database, first_message="gym")
    worker.run_until_idle()
    first, second = pending(client, case_id)
    decide(client, first)
    worker.run_until_idle()
    assert len(connector.sent) == 1 and pending(client, case_id) == [second]
    decide(client, second, "reject")
    worker.run_until_idle()
    assert len(connector.sent) == 1 and kinds(database, case_id)[-1] == EventKind.RUN_FINISHED


@pytest.mark.parametrize("dies_before", ["queueing the email", "marking the decision done"])
def test_a_worker_dying_on_one_draft_keeps_the_other(database, connector, monkeypatch, make_worker, client, dies_before):
    worker = make_worker([TWO_EMAILS, reply("Done.")])
    case_id = make_case(database, first_message="gym")
    worker.run_until_idle()
    first, second = pending(client, case_id)
    decide(client, first)

    def die(*args, **kwargs):
        raise PowerCut

    target = (recoup.agent.tools, "queue_email") if dies_before == "queueing the email" else (recoup.worker, "mark_input_done")
    with monkeypatch.context() as patch, pytest.raises(PowerCut):
        patch.setattr(*target, die)
        worker.run_until_idle()
    worker.run_until_idle()

    assert len(connector.sent) == 1 and pending(client, case_id) == [second]
    decide(client, second)
    worker.run_until_idle()
    assert len(connector.sent) == 2 and "withdrawn" not in conversation(worker, case_id)


def test_a_worker_dying_next_to_a_paused_draft_picks_the_run_up_again(database, connector, monkeypatch, make_worker, client):
    worker = make_worker([STEP_AND_EMAIL, reply("Sent.")])
    case_id = make_case(database, first_message="gym")

    def die(*args, **kwargs):
        raise PowerCut

    with monkeypatch.context() as patch, pytest.raises(PowerCut):
        patch.setattr(recoup.agent.tools, "suggest_step", die)
        worker.run_until_idle()
    worker.run_until_idle()

    assert EventKind.STEP_SUGGESTED in kinds(database, case_id) and len(pending(client, case_id)) == 1
    assert conversation(worker, case_id).count("gym") == 1  # the message wasn't sent in again


def test_a_follow_up_waits_until_the_email_is_out(database, make_worker, client):
    follow_up = {"days_from_now": 7, "reason": "Check for a reply."}
    worker = make_worker([
        together(tool_call("send_email", EMAIL, "email_1"), tool_call("schedule_follow_up", follow_up, "timer_1")),
        tool_call("schedule_follow_up", follow_up, "timer_2"), reply("Done."),
    ])
    case_id = make_case(database, first_message="gym")
    worker.run_until_idle()
    assert EventKind.TIMER_SCHEDULED not in kinds(database, case_id)
    decide(client, pending(client, case_id)[0])
    worker.run_until_idle()
    assert kinds(database, case_id).count(EventKind.TIMER_SCHEDULED) == 1


def test_subagents_have_no_tools_that_act(make_worker):
    """They'd be outside the approvals. One of ours has the built-in subagent's name, so that one is never added."""
    assert BILL_AUDITOR["tools"] == READER["tools"] == [] and READER["name"] == "general-purpose"
