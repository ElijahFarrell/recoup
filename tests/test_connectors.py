"""The agent reads only the accounts its user connected, and sending never happens twice."""

import base64
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from composio_client import APIConnectionError
from langgraph.checkpoint.memory import InMemorySaver

from recoup.agent import build_agent
from recoup.api import create_app
from recoup.config import get_settings
from recoup.constants import DEV_USER_ID, ConnectorName, EventKind
from recoup.connectors import SEND_GMAIL_ACTION, ConnectorError, ConnectorOutcomeUnknown, Connectors, ReadAction
from recoup.email import DeliveryUnknown, GmailConnector, OutgoingEmail
from recoup.email.mailbox import Accounts, EmailAttachment, GmailMailbox, MailboxEmail, SearchResult
from recoup.events import load_events_after
from recoup.files import MAX_FILE_BYTES
from recoup.models import UploadedFile
from recoup.testing import ScriptedChatModel, make_case, reply, scripted_model, tool_call
from recoup.worker import Worker

BILL = MailboxEmail("msg_1", "thread_1", "billing@acme.example", "Your statement", "2026-12-01T10:00:00Z", "You owe $340")


class FakeMailbox:
    def __init__(self, error: str | None = None) -> None:
        self.error = error
        self.searches: list[tuple[str, str]] = []

    def search(self, owner_id, query, limit):
        self.searches.append((owner_id, query))
        if self.error:
            raise ConnectorError(self.error)
        return SearchResult([BILL])

    def read_thread(self, owner_id, thread_id, address=None):
        return [BILL]


def run_search(database, connector, mailbox) -> list[dict]:
    case_id = make_case(database, first_message="find my bill")
    script = [tool_call("search_mailbox", {"query": "from:acme"}, "call_1"), reply("Done")]
    graph = build_agent(model=scripted_model(script), checkpointer=InMemorySaver(), mailbox=mailbox)
    Worker(database=database, graph=graph, connector=connector, settings=get_settings()).run_until_idle()
    return load_events_after(database, case_id, 0)


def tool_result(events) -> str:
    return next(event["payload"]["content"] for event in events if event["kind"] == EventKind.TOOL_RESULT)


def test_search_reads_the_case_owners_mailbox(database, connector):
    mailbox = FakeMailbox()
    events = run_search(database, connector, mailbox)

    assert mailbox.searches == [(DEV_USER_ID, "from:acme")]
    assert json.loads(tool_result(events))["results"][0]["text"] == "You owe $340"


def test_an_unreadable_mailbox_does_not_fail_the_run(database, connector):
    events = run_search(database, connector, FakeMailbox(error="no connected account"))

    assert "no connected account" in tool_result(events)
    assert EventKind.RUN_FAILED not in [event["kind"] for event in events]
    assert events[-1]["kind"] == EventKind.RUN_FINISHED


def fake_composio(execute) -> Connectors:
    return Connectors(SimpleNamespace(tools=SimpleNamespace(execute=execute)))


def test_threads_come_back_oldest_first():
    messages = [{"messageId": "b", "messageTimestamp": "2026-12-02"}, {"messageId": "a", "messageTimestamp": "2026-12-01"}]
    connectors = fake_composio(lambda slug, arguments, user_id: {"successful": True, "error": None, "data": {"messages": messages}})

    assert [email.message_id for email in GmailMailbox(connectors).read_thread("someone", "thread_1")] == ["a", "b"]


def test_a_failed_call_is_a_connector_error():
    connectors = fake_composio(lambda slug, arguments, user_id: {"successful": False, "error": "rate limited", "data": {}})
    with pytest.raises(ConnectorError, match="rate limited"):
        GmailMailbox(connectors).search("someone", "x", 1)


def test_the_only_action_that_changes_anything_is_sending_gmail():
    verbs = ("FETCH", "SEARCH", "GET", "FIND", "LIST", "DOWNLOAD")
    assert all(action.split("_")[1] in verbs for action in ReadAction)
    assert SEND_GMAIL_ACTION not in list(ReadAction)


def test_the_model_only_sees_tools_for_connected_accounts(database, connector):
    offered: list[set[str]] = []

    class RecordingModel(ScriptedChatModel):
        def bind_tools(self, tools, **kwargs):
            offered.append({tool.name for tool in tools if hasattr(tool, "name")})
            return self

    case_id = make_case(database, first_message="hi")
    model = RecordingModel(messages=iter([reply("Hello")]))
    graph = build_agent(model=model, checkpointer=InMemorySaver(), mailbox=FakeMailbox(), connectors=fake_composio(None))
    worker = Worker(database=database, graph=graph, connector=connector, settings=get_settings())
    worker.find_connected = lambda owner_id: frozenset({ConnectorName.OUTLOOK})
    worker.run_until_idle()

    assert load_events_after(database, case_id, 0)[-1]["kind"] == EventKind.RUN_FINISHED
    assert "search_outlook" in offered[-1] and "send_email" in offered[-1]
    assert not {"search_mailbox", "search_drive", "search_calendar"} & offered[-1]


def test_a_broken_connection_while_sending_is_reported_as_unknown():
    def execute(slug, arguments, user_id):
        raise APIConnectionError(message="reset", request=None)

    email = OutgoingEmail(case_id="c", owner_id="someone", to_address="a@b.example", subject="s", body="b")
    with pytest.raises(ConnectorOutcomeUnknown):
        fake_composio(execute).send_gmail("someone", from_address=None, to_address="a@b.example", subject="s", body="b")
    with pytest.raises(DeliveryUnknown):
        GmailConnector(fake_composio(execute)).send(email, idempotency_key="k")


# ---------- opening files ----------

PDF = b"%PDF-1.7 renews on 12/25/2026"
WITH_RECEIPT = MailboxEmail("msg_1", "thread_1", "a@b.example", "Receipt", "2026-11-25", "See attached", (EmailAttachment("msg_1", "x" * 400, "receipt.pdf"),))


class MailboxWithReceipt(FakeMailbox):
    def __init__(self, content: bytes) -> None:
        super().__init__()
        self.content = content

    def read_thread(self, owner_id, thread_id, address=None):
        return [WITH_RECEIPT]

    def download(self, owner_id, attachment):
        assert attachment == WITH_RECEIPT.attachments[0]
        return self.content


def open_receipt(database, connector, content: bytes, file_name: str = "receipt.pdf"):
    """Two reads of the same attachment. Returns (events, the prompts the model saw)."""
    prompts = []

    class RecordingModel(ScriptedChatModel):
        def _generate(self, messages, *args, **kwargs):
            prompts.append(messages)
            return super()._generate(messages, *args, **kwargs)

    case_id = make_case(database, first_message="when does it renew?")
    read = {"thread_id": "thread_1", "file_name": file_name}
    script = [tool_call("read_email_attachment", read, "call_1"), tool_call("read_email_attachment", read, "call_2"), reply("Done")]
    graph = build_agent(model=RecordingModel(messages=iter(script)), checkpointer=InMemorySaver(), mailbox=MailboxWithReceipt(content))
    Worker(database=database, graph=graph, connector=connector, settings=get_settings()).run_until_idle()
    stored = str(graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"])
    return load_events_after(database, case_id, 0), prompts, stored


def test_the_agent_sees_inside_an_attachment_but_the_checkpoint_does_not_hold_it(database, connector):
    events, prompts, stored = open_receipt(database, connector, PDF)

    encoded = base64.b64encode(PDF).decode()
    assert events[-1]["kind"] == EventKind.RUN_FINISHED
    assert encoded in str(prompts[1][-1].content) and prompts[1][-1].type == "human"
    assert encoded not in stored and encoded not in json.dumps(events)
    with database.transaction() as session:
        assert session.query(UploadedFile).count() == 1  # read twice, kept once


@pytest.mark.parametrize(
    ("content", "file_name", "problem"),
    [
        (b"PK\x03\x04\x00docx", "receipt.pdf", "Save this one as a PDF"),
        (b"%PDF-" + b"x" * MAX_FILE_BYTES, "receipt.pdf", "over 4 MB"),
        (PDF, "other.pdf", "This conversation has: ['receipt.pdf']"),
    ],
)
def test_a_file_that_cannot_be_opened_is_explained_and_the_run_goes_on(database, connector, content, file_name, problem):
    events, _, _ = open_receipt(database, connector, content, file_name)
    assert problem in tool_result(events) and events[-1]["kind"] == EventKind.RUN_FINISHED


# ---------- asking for an account ----------


def test_a_connect_card_is_shown_once_and_brings_its_user_back_to_the_case(database, connector):
    ask = {"account": "gmail", "reason": "Your receipt is probably there."}
    script = [tool_call("ask_to_connect", ask, "call_1"), tool_call("ask_to_connect", ask, "call_2"), reply("Connect Gmail?"), reply("Thanks.")]
    connectors = fake_composio(None)
    graph = build_agent(model=scripted_model(script), checkpointer=InMemorySaver(), connectors=connectors)
    worker = Worker(database=database, graph=graph, connector=connector, settings=get_settings())
    worker.find_connected = lambda owner_id: frozenset()
    case_id = make_case(database, first_message="the bill is in my email")
    worker.run_until_idle()
    cards = [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.STEP_SUGGESTED]
    assert [(card["connector"], card["title"]) for card in cards] == [("gmail", "Connect Gmail")]

    returns = []
    connectors.sign_in_link = lambda owner_id, name, return_to: returns.append(return_to) or "https://sign-in.example"
    client = TestClient(create_app(database, Accounts(connectors, FakeMailbox())))
    assert client.post("/connectors/gmail/connect", params={"case_id": case_id}).json() == {"sign_in_url": "https://sign-in.example"}
    assert client.post("/connectors/gmail/connect", params={"case_id": "//evil.example"}).status_code == 404
    client.post("/connectors/gmail/connect")
    client.post("/connectors/gmail/connect", params={"connect_from": "home"})
    web_url = get_settings().web_url
    assert returns == [f"{web_url}/cases/{case_id}", f"{web_url}/settings/connectors", f"{web_url}/"]

    assert client.post(f"/cases/{case_id}/steps/call_1", json={"outcome": "done"}).status_code == 202
    worker.run_until_idle()
    assert load_events_after(database, case_id, 0)[-1]["kind"] == EventKind.RUN_FINISHED
