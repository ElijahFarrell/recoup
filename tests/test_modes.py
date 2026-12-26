"""What each mode lets the agent do without asking, and that switching modes can't undo a decision."""

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from recoup.agent import build_agent
from recoup.api import create_app
from recoup.config import get_settings
from recoup.constants import AgentMode, EventKind
from recoup.email.mailbox import MailboxEmail, SearchResult
from recoup.events import load_events_after
from recoup.models import InboxItem
from recoup.testing import CRASH, make_case, reply, scripted_model, tool_call
from recoup.worker import Worker

EMAIL = {"to_address": "a@b.example", "subject": "s", "body": "b"}
SEND = tool_call("send_email", EMAIL, "call_send")
SEARCH = tool_call("search_mailbox", {"query": "starz"}, "call_search")


class CountingMailbox:
    def __init__(self) -> None:
        self.searches = 0

    def search(self, owner_id, query, limit):
        self.searches += 1
        return SearchResult([MailboxEmail("m1", "t1", "billing@starz.example", "Receipt", "2026-12-01", "$74.99")])

    def read_thread(self, owner_id, thread_id, address=None):
        return []


@pytest.fixture
def start(database, connector):
    """start(mode, script) → (client, worker, case id, mailbox), with the first message already handled."""

    def factory(mode: AgentMode, script):
        mailbox = CountingMailbox()
        graph = build_agent(model=scripted_model(script), checkpointer=InMemorySaver(), mailbox=mailbox)
        worker = Worker(database=database, graph=graph, connector=connector, settings=get_settings())
        client = TestClient(create_app(database))
        case_id = make_case(database, first_message="get my money back")
        assert client.put(f"/cases/{case_id}/mode", json={"mode": mode}).json()["mode"] == mode
        worker.run_until_idle()
        return client, worker, case_id, mailbox

    return factory


def pending(client, case_id) -> list:
    return client.get(f"/cases/{case_id}/approvals").json()


def test_ask_mode_asks_before_looking_and_before_sending(start, connector):
    client, worker, case_id, mailbox = start(AgentMode.ASK, [SEARCH, SEND, reply("Sent.")])
    [lookup] = pending(client, case_id)
    assert lookup["action_requests"][0]["name"] == "search_mailbox" and mailbox.searches == 0

    client.post(f"/approvals/{lookup['id']}", json={"decision": "approve"})
    worker.run_until_idle()
    [draft] = pending(client, case_id)
    assert mailbox.searches == 1 and draft["action_requests"][0]["name"] == "send_email" and connector.sent == []


def test_auto_mode_looks_things_up_but_waits_to_send(start, connector):
    client, _, case_id, mailbox = start(AgentMode.AUTO, [SEARCH, SEND, reply("Sent.")])
    assert mailbox.searches == 1 and connector.sent == []
    assert [approval["action_requests"][0]["name"] for approval in pending(client, case_id)] == ["send_email"]


def test_full_access_sends_without_asking(start, database, connector):
    client, _, case_id, _ = start(AgentMode.FULL_ACCESS, [SEARCH, SEND, reply("Sent.")])
    assert len(connector.sent) == 1 and pending(client, case_id) == []
    assert EventKind.APPROVAL_REQUESTED not in [event["kind"] for event in load_events_after(database, case_id, 0)]


@pytest.mark.parametrize("decision, emails_sent", [("reject", 0), ("approve", 1)])
def test_switching_to_full_access_never_overrides_a_decision(start, connector, decision, emails_sent):
    """Without freezing the paused run's mode, LangChain drops the rejection and sends the email."""
    client, worker, case_id, _ = start(AgentMode.AUTO, [SEND, reply("Okay.")])
    [draft] = pending(client, case_id)
    client.put(f"/cases/{case_id}/mode", json={"mode": AgentMode.FULL_ACCESS})
    worker.run_until_idle()
    assert connector.sent == []  # switching alone sends nothing

    client.post(f"/approvals/{draft['id']}", json={"decision": decision})
    worker.run_until_idle()
    assert len(connector.sent) == emails_sent


def test_a_lookup_rejected_after_leaving_ask_mode_does_not_happen(start):
    client, worker, case_id, mailbox = start(AgentMode.ASK, [SEARCH, reply("Then tell me the amount.")])
    [lookup] = pending(client, case_id)
    client.put(f"/cases/{case_id}/mode", json={"mode": AgentMode.AUTO})
    client.post(f"/approvals/{lookup['id']}", json={"decision": "reject"})
    worker.run_until_idle()
    assert mailbox.searches == 0


def test_leaving_full_access_holds_even_for_a_run_that_crashed(start, database, connector):
    client, worker, case_id, _ = start(AgentMode.FULL_ACCESS, [SEARCH, CRASH, SEND, reply("ok")])
    client.put(f"/cases/{case_id}/mode", json={"mode": AgentMode.AUTO})
    with database.transaction() as session:
        session.query(InboxItem).update({"not_before": None})
    worker.run_until_idle()
    assert connector.sent == [] and len(pending(client, case_id)) == 1


@pytest.mark.parametrize("mode", AgentMode)
@pytest.mark.parametrize("problem", [{"to_address": "PLACEHOLDER"}, {"body": "I wrote to you on [date]."}])
def test_an_unfinished_draft_never_reaches_the_user_or_goes_out(start, connector, mode, problem):
    unfinished = tool_call("send_email", EMAIL | problem, "call_send")
    client, _, case_id, _ = start(mode, [unfinished, reply("What's their email address?")])
    assert pending(client, case_id) == [] and connector.sent == []
