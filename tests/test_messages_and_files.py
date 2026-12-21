"""Writing to a case settles what was waiting, and attached files reach the model but not the checkpoint."""

import base64

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from recoup.agent import build_agent
from recoup.api import create_app
from recoup.config import get_settings
from recoup.constants import EventKind
from recoup.events import load_events_after
from recoup.files import MAX_BYTES_SHOWN_TO_MODEL, MAX_FILE_BYTES
from recoup.testing import ScriptedChatModel, make_case, reply, tool_call
from recoup.worker import Worker

EMAIL = {"to_address": "a@b.example", "subject": "s", "body": "b"}
STEP = {"title": "Cancel Starz", "instructions": "Click cancel."}
PNG = b"\x89PNG\r\n\x1a\n" + b"pretend pixels"
PDF = b"%PDF-1.4 pretend bill"

seen_by_model: list = []


class WatchedModel(ScriptedChatModel):
    def _generate(self, messages, **kwargs):
        seen_by_model.append(messages)
        return super()._generate(messages, **kwargs)


@pytest.fixture
def watched(database, connector):
    def factory(script):
        seen_by_model.clear()
        graph = build_agent(model=WatchedModel(messages=iter(script)), checkpointer=InMemorySaver())
        return TestClient(create_app(database)), Worker(database=database, graph=graph, connector=connector, settings=get_settings())

    return factory


def upload(client, content: bytes, name: str = "bill.pdf"):
    return client.post("/files", params={"name": name}, content=content)


def kinds(database, case_id) -> list[str]:
    return [event["kind"] for event in load_events_after(database, case_id, 0)]


def test_a_message_clears_the_waiting_draft_at_once(database, make_worker):
    """Before any worker runs: the box is gone as soon as the message is in."""
    worker = make_worker([tool_call("send_email", EMAIL, "c1"), reply("Changed.")])
    case_id = make_case(database, first_message="dispute it")
    worker.run_until_idle()
    client = TestClient(create_app(database))
    client.post(f"/cases/{case_id}/inputs", json={"text": "make it shorter"})
    assert client.get(f"/cases/{case_id}/approvals").json() == []
    assert kinds(database, case_id)[-2:] == [EventKind.INPUT_RECEIVED, EventKind.APPROVAL_REPLACED]

    worker.run_until_idle()
    messages = worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"]
    assert any("It was not sent" in str(message.content) for message in messages)


@pytest.mark.parametrize("text, emails_sent", [("Yes, send it!", 1), ("yes", 0), ("don't send it", 0), ("send it to my lawyer", 0)])
def test_only_a_clear_go_ahead_approves(database, connector, make_worker, text, emails_sent):
    worker = make_worker([tool_call("send_email", EMAIL, "c1"), reply("Okay.")])
    case_id = make_case(database, first_message="dispute it")
    worker.run_until_idle()
    TestClient(create_app(database)).post(f"/cases/{case_id}/inputs", json={"text": text})
    worker.run_until_idle()
    assert len(connector.sent) == emails_sent


def test_a_message_closes_an_open_step(database, make_worker):
    worker = make_worker([tool_call("ask_user_to_do", STEP, "step_1"), reply("Do this."), reply("Got it.")])
    case_id = make_case(database, first_message="starz")
    worker.run_until_idle()
    client = TestClient(create_app(database))
    client.post(f"/cases/{case_id}/inputs", json={"text": "I already cancelled"})
    assert EventKind.STEP_REPLACED in kinds(database, case_id)
    assert client.post(f"/cases/{case_id}/steps/step_1", json={"outcome": "done"}).status_code == 409
    worker.run_until_idle()
    messages = worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"]
    assert any("Cancel Starz" in str(message.content) and "closed the step" in str(message.content) for message in messages)


def test_files_reach_the_model_but_not_the_checkpoint_or_the_log(database, watched):
    client, worker = watched([reply("I see the bill."), reply("Still see it.")])
    file_ids = [upload(client, PNG, "photo.png").json()["id"], upload(client, PDF).json()["id"], upload(client, b"owed: $40", "note.txt").json()["id"]]
    case = client.post("/cases", json={"title": "Bill", "file_ids": file_ids}).json()
    worker.run_until_idle()
    client.post(f"/cases/{case['id']}/inputs", json={"text": "and now?"})
    worker.run_until_idle()

    assert len(seen_by_model) == 2
    for messages in seen_by_model:
        shown = str([message.content for message in messages])
        assert base64.b64encode(PNG).decode() in shown and base64.b64encode(PDF).decode() in shown and "owed: $40" in shown
    checkpoint = str(worker.graph.get_state({"configurable": {"thread_id": case["id"]}}).values["messages"])
    log = str(load_events_after(database, case["id"], 0))
    for stored in (checkpoint, log):
        assert base64.b64encode(PNG).decode() not in stored and file_ids[0] in stored


def test_the_oldest_files_make_room_for_new_ones(database, watched):
    client, worker = watched([reply("ok")])
    big = b"%PDF-" + b"x" * (MAX_FILE_BYTES - 5)
    count = MAX_BYTES_SHOWN_TO_MODEL // MAX_FILE_BYTES + 1
    file_ids = [upload(client, big, f"scan{number}.pdf").json()["id"] for number in range(count)]
    client.post("/cases", json={"title": "Scans", "file_ids": file_ids})
    worker.run_until_idle()
    # LangChain hands fake models its own block format; the file name ends up in `extras`.
    blocks = [block for message in seen_by_model[0] if isinstance(message.content, list) for block in message.content]
    assert [block["extras"]["filename"] for block in blocks if block["type"] == "file"] == [f"scan{n}.pdf" for n in range(1, count)]
    assert any("attached earlier: scan0.pdf" in block.get("text", "") for block in blocks)


@pytest.mark.parametrize("content, reason", [
    (b"", "empty"), (b"PK\x03\x04\x00\x00\xff", "PDF"), (b"%PDF-1.4 /Encrypt 5 0 R", "password"), (b"a" * (MAX_FILE_BYTES + 1), "4 MB"),
])
def test_unreadable_files_are_refused_with_a_reason(database, content, reason):
    response = upload(TestClient(create_app(database)), content)
    assert response.status_code == 415 and reason in response.json()["detail"]


def test_the_type_comes_from_the_bytes(database):
    client = TestClient(create_app(database))
    file = upload(client, b"<script>alert(1)</script>", "photo.png").json()
    served = client.get(f"/files/{file['id']}")
    assert served.headers["content-type"].startswith("text/plain") and served.headers["x-content-type-options"] == "nosniff"


def test_only_unsent_files_can_be_removed(database):
    client = TestClient(create_app(database))
    unsent, sent = upload(client, PDF).json()["id"], upload(client, PDF).json()["id"]
    client.post("/cases", json={"title": "Bill", "file_ids": [sent]})
    for file_id in (unsent, sent):
        client.delete(f"/files/{file_id}")
    assert [client.get(f"/files/{file_id}").status_code for file_id in (unsent, sent)] == [404, 200]
    assert client.post("/cases", json={"title": "Bill", "file_ids": [unsent]}).status_code == 404


def test_an_empty_message_is_refused(database):
    case_id = make_case(database)
    assert TestClient(create_app(database)).post(f"/cases/{case_id}/inputs", json={"text": "  "}).status_code == 422
