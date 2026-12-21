"""Streaming that resumes from Last-Event-ID, and runs that survive the process going away."""

import json

from fastapi.testclient import TestClient

from recoup.api import create_app
from recoup.checkpointing import make_checkpointer
from recoup.cli import _parse_sse
from recoup.testing import make_case, reply, tool_call


def read_stream(client: TestClient, case_id: str, headers: dict | None = None) -> list[dict]:
    response = client.get(f"/cases/{case_id}/events", params={"follow": False}, headers=headers or {})
    return [json.loads(data) for _event_id, data in _parse_sse(response.text.splitlines())]


def test_stream_resumes_after_last_event_id(database):
    client = TestClient(create_app(database))
    case_id = make_case(database, first_message="hello")
    for text in ["one", "two", "three"]:
        client.post(f"/cases/{case_id}/inputs", json={"text": text})

    everything = read_stream(client, case_id)
    assert len(everything) == 5  # case.created + 4 inputs

    resumed = read_stream(client, case_id, headers={"Last-Event-ID": "3"})
    assert [event["seq"] for event in resumed] == [4, 5]


def test_sse_wire_format_carries_ids(database):
    client = TestClient(create_app(database))
    case_id = make_case(database)
    body = client.get(f"/cases/{case_id}/events", params={"follow": False}).text
    assert "id: 1" in body and "event: case.created" in body


def test_parked_run_survives_a_restart(database, connector, make_worker, tmp_path):
    """Park on an approval, throw the worker and its checkpointer away, approve, and finish on a new one."""
    checkpoint_url = f"sqlite:///{tmp_path / 'checkpoints.db'}"
    email_args = {"to_address": "billing@acme.example", "subject": "Dispute", "body": "Please fix the bill."}

    first_worker = make_worker([tool_call("send_email", email_args, "call_send_1")], checkpointer=make_checkpointer(checkpoint_url))
    client = TestClient(create_app(database))
    case = client.post("/cases", json={"title": "Acme", "details": "Dispute it."}).json()
    first_worker.run_until_idle()
    approval_id = client.get(f"/cases/{case['id']}/approvals").json()[0]["id"]
    del first_worker  # "the process died"

    client.post(f"/approvals/{approval_id}", json={"decision": "approve"})
    second_worker = make_worker([reply("Sent.")], checkpointer=make_checkpointer(checkpoint_url), worker_id="worker_new")
    second_worker.run_until_idle()

    assert len(connector.sent) == 1
    assert read_stream(client, case["id"])[-1]["kind"] in ("run.finished", "email.sent")
