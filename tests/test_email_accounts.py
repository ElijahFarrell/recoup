"""Several email accounts: all are searched, and an email only ever leaves from the one the user saw."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select

from recoup.agent import build_agent
from recoup.api import create_app
from recoup.config import get_settings
from recoup.connectors import ConnectorError, Connectors
from recoup.constants import DEV_USER_ID, AgentMode, ConnectorName, EventKind
from recoup.deletion import delete_account
from recoup.email import GmailConnector
from recoup.email.mailbox import Accounts, GmailMailbox
from recoup.email_accounts import accounts_of
from recoup.email_replies import collect_replies
from recoup.events import load_events_after
from recoup.models import Case, ConnectedEmail, OutboxMessage
from recoup.outbox import deliver_pending
from recoup.testing import make_case, reply, scripted_model, tool_call
from recoup.worker import Worker

HOME, WORK = "sam@home.example", "sam@work.example"
DRAFT = {"to_address": "billing@acme.example", "subject": "Refund", "body": "Please refund me."}


class FakeComposio:
    """Gmail accounts by Composio's id, in the order they were connected. Each has one conversation, named after its id."""

    def __init__(self, **addresses: str) -> None:
        self.addresses = addresses
        self.broken: set[str] = set()
        self.sent: list[tuple[str, str]] = []  # (account id, action)
        self.tools = SimpleNamespace(execute=self.execute)
        self.connected_accounts = SimpleNamespace(list=self.list, delete=lambda account_id, revoke_on_delete: self.addresses.pop(account_id))

    def list(self, user_ids, toolkit_slugs):
        return SimpleNamespace(items=[
            SimpleNamespace(id=account_id, status="ACTIVE", created_at=f"2026-12-0{number}", toolkit=SimpleNamespace(slug="gmail"))
            for number, account_id in reversed(list(enumerate(self.addresses)))  # newest first, like Composio
        ])

    def execute(self, action, arguments, user_id, connected_account_id):
        if connected_account_id in self.broken:
            return {"successful": False, "error": "token expired", "data": {}}
        message = {"messageId": f"m_{connected_account_id}", "threadId": connected_account_id, "sender": "billing@acme.example", "messageTimestamp": "2026-12-01"}
        match action:
            case "GMAIL_GET_PROFILE":
                data = {"emailAddress": self.addresses[connected_account_id].title()}
            case "GMAIL_FETCH_EMAILS":
                data = {"messages": [message]}
            case "GMAIL_FETCH_MESSAGE_BY_THREAD_ID":
                data = {"messages": [message] if arguments["thread_id"] == connected_account_id else []}
            case _:
                self.sent.append((connected_account_id, action))
                data = {"id": f"sent_{len(self.sent)}", "threadId": connected_account_id}
        return {"successful": True, "error": None, "data": data}


@pytest.fixture
def composio() -> FakeComposio:
    return FakeComposio(home=HOME, work=WORK)


@pytest.fixture
def connectors(composio, database) -> Connectors:
    connectors = Connectors(composio, database)
    connectors.connected(DEV_USER_ID)
    return connectors


@pytest.fixture
def client(database, connectors) -> TestClient:
    return TestClient(create_app(database, Accounts(connectors, GmailMailbox(connectors))))


@pytest.fixture
def play(database, connectors):
    """play(script, mode) → (case id, worker), run until the agent waits or is done."""

    def start(script, mode=AgentMode.AUTO, case_id=None):
        graph = build_agent(model=scripted_model(script), checkpointer=InMemorySaver(), mailbox=GmailMailbox(connectors))
        worker = Worker(database=database, graph=graph, connector=GmailConnector(connectors), settings=get_settings())
        if case_id is None:
            case_id = make_case(database, first_message="get my money back")
            with database.transaction() as session:
                session.get_one(Case, case_id).mode = mode
        worker.run_until_idle()
        return case_id, worker

    return start


def addresses(database) -> list[str]:
    with database.transaction() as session:
        return [account.address for account in accounts_of(session, DEV_USER_ID, ConnectorName.GMAIL)]


def asked(database, case_id) -> dict:
    return [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.APPROVAL_REQUESTED][-1]


def send(name="send_1", **more):
    return tool_call("send_email", DRAFT | more, name)


# ---------- the list ----------


def test_the_oldest_is_the_default_until_the_user_picks_one(database, client):
    gmail = next(connector for connector in client.get("/connectors").json()["connectors"] if connector["name"] == "gmail")
    assert gmail == {"name": "gmail", "connected": True, "addresses": [HOME, WORK]}
    assert client.put("/connectors/gmail/default", json={"address": WORK}).status_code == 204
    assert addresses(database) == [WORK, HOME]
    assert client.put("/connectors/gmail/default", json={"address": "someone@else.example"}).status_code == 404


def test_disconnecting_one_leaves_the_other(database, client, composio):
    composio.addresses["home_again"] = HOME  # signed in twice
    client.get("/connectors")
    assert client.delete("/connectors/gmail", params={"address": HOME}).status_code == 204
    assert list(composio.addresses) == ["work"] and addresses(database) == [WORK]


def test_an_account_that_cannot_say_its_address_is_asked_again_later(database, connectors, composio):
    composio.addresses["new"] = "new@home.example"
    composio.broken = {"new"}
    connectors.connected(DEV_USER_ID)
    assert addresses(database) == [HOME, WORK]
    composio.broken = set()
    connectors.connected(DEV_USER_ID)
    assert addresses(database) == [HOME, WORK, "new@home.example"]


def test_there_is_a_limit(client, composio):
    composio.addresses |= {f"more_{number}": f"{number}@home.example" for number in range(3)}
    client.get("/connectors")
    assert client.post("/connectors/gmail/connect").status_code == 409


def test_deleting_the_account_forgets_them(database, connectors):
    with database.transaction() as session:
        delete_account(session, DEV_USER_ID)
    connectors.connected(DEV_USER_ID)  # a worker that was still going
    with database.transaction() as session:
        assert session.scalars(select(ConnectedEmail)).all() == []


# ---------- reading ----------


def test_every_account_is_searched_and_each_email_says_where_it_is(connectors):
    found = GmailMailbox(connectors).search(DEV_USER_ID, "acme", 10)
    assert {email.mailbox for email in found.emails} == {HOME, WORK} and found.unreachable == ()


def test_one_broken_account_does_not_hide_the_other(connectors, composio):
    composio.broken = {"home"}
    found = GmailMailbox(connectors).search(DEV_USER_ID, "acme", 10)
    assert [email.mailbox for email in found.emails] == [WORK] and found.unreachable == (HOME,)
    composio.broken = {"home", "work"}
    with pytest.raises(ConnectorError, match="token expired"):
        GmailMailbox(connectors).search(DEV_USER_ID, "acme", 10)


def test_a_conversation_is_found_in_whichever_account_has_it(connectors):
    assert [email.mailbox for email in GmailMailbox(connectors).read_thread(DEV_USER_ID, "work")] == [WORK]


# ---------- sending ----------


@pytest.mark.parametrize("address, account_id", [(HOME, "home"), (WORK, "work")])
def test_the_draft_says_where_it_goes_out_from(database, client, composio, play, address, account_id):
    case_id, worker = play([send(from_address=address), reply("Sent.")])
    draft = asked(database, case_id)
    assert draft["from_address"] == address and draft["from_options"] == [HOME, WORK]
    client.post(f"/approvals/{draft['approval_id']}", json={"decision": "approve"})
    worker.run_until_idle()
    assert composio.sent == [(account_id, "GMAIL_SEND_EMAIL")]


@pytest.mark.parametrize("agent_picks", ["", "attacker@evil.example"])
def test_a_draft_without_one_of_their_mailboxes_goes_back_to_the_agent(database, play, agent_picks):
    case_id, _ = play([send(from_address=agent_picks), send("send_2", from_address=WORK), reply("Sent.")])
    requests = [event["payload"]["from_address"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.APPROVAL_REQUESTED]
    assert requests == [WORK]


def test_with_one_mailbox_the_agent_need_not_say(database, client, play):
    client.delete("/connectors/gmail", params={"address": WORK})
    case_id, _ = play([send(), reply("Sent.")])
    assert asked(database, case_id)["from_address"] == HOME


def test_the_user_can_pick_another_account_and_the_conversation_stays_there(database, client, composio, play, connectors):
    case_id, worker = play([send(from_address=HOME), reply("Sent."), send("send_2", subject="Second request"), reply("Sent again.")])
    approval_id = asked(database, case_id)["approval_id"]
    assert client.post(f"/approvals/{approval_id}", json={"decision": "approve", "from_address": "x@y.example"}).status_code == 422
    assert client.post(f"/approvals/{approval_id}", json={"decision": "approve", "from_address": WORK}).status_code == 202
    worker.run_until_idle()
    assert collect_replies(database, GmailMailbox(connectors), DEV_USER_ID) == 1

    worker.run_until_idle()
    follow_up = asked(database, case_id)
    assert follow_up["from_address"] == WORK and follow_up["from_options"] == [] and follow_up["reply_subject"] == "Re: Refund"
    assert client.post(f"/approvals/{follow_up['approval_id']}", json={"decision": "approve", "from_address": HOME}).status_code == 422
    client.post(f"/approvals/{follow_up['approval_id']}", json={"decision": "approve"})
    worker.run_until_idle()
    assert composio.sent == [("work", "GMAIL_SEND_EMAIL"), ("work", "GMAIL_REPLY_TO_THREAD")]


def test_an_approved_email_never_leaves_from_another_account(database, client, composio, play):
    case_id, worker = play([send(from_address=WORK), reply("It isn't connected.")])
    client.post(f"/approvals/{asked(database, case_id)['approval_id']}", json={"decision": "approve"})
    client.delete("/connectors/gmail", params={"address": WORK})
    worker.run_until_idle()
    assert composio.sent == []


def test_a_queued_email_whose_account_is_gone_is_not_sent(database, client, composio, connectors):
    case_id = make_case(database)
    with database.transaction() as session:
        session.add(OutboxMessage(case_id=case_id, idempotency_key="k", from_address=WORK, **DRAFT))
    client.delete("/connectors/gmail", params={"address": WORK})
    assert deliver_pending(database, GmailConnector(connectors)) == 0 and composio.sent == []


def test_a_conversation_in_a_gone_account_needs_the_users_word_even_with_full_access(database, client, composio, play):
    case_id, _ = play([send(from_address=WORK), reply("Sent.")], mode=AgentMode.FULL_ACCESS)
    assert composio.sent == [("work", "GMAIL_SEND_EMAIL")]
    client.delete("/connectors/gmail", params={"address": WORK})
    client.post(f"/cases/{case_id}/inputs", json={"text": "follow up"})
    play([send("send_2", subject="Again"), reply("Which one?")], case_id=case_id)
    assert len(composio.sent) == 1
    client.post(f"/cases/{case_id}/inputs", json={"text": "use my home one"})
    play([send("send_3", subject="Again", from_address=HOME), reply("Sent.")], case_id=case_id)
    assert composio.sent[1:] == [("home", "GMAIL_SEND_EMAIL")]
