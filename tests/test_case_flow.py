"""A whole case, end to end: open → agent drafts → parks on approval → approve → email sent once → follow-up."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from recoup.api import create_app
from recoup.cli import _parse_sse
from recoup.constants import EventKind
from recoup.db import utc_now
from recoup.events import load_events_after
from recoup.models import Approval, OutboxMessage, Timer
from recoup.testing import make_case, reply, tool_call
from recoup.timers import fire_due_timers

DISPUTE_EMAIL = {
    "to_address": "billing@acme-health.example",
    "subject": "Dispute: duplicate charge on account 4471",
    "body": "Hello, I was billed twice for the same visit on 2026-11-03 ($340). Please correct it. - Sam",
}


def stream_events(client: TestClient, case_id: str, last_event_id: int | None = None) -> list[dict]:
    import json

    headers = {"Last-Event-ID": str(last_event_id)} if last_event_id is not None else {}
    response = client.get(f"/cases/{case_id}/events", params={"follow": False}, headers=headers)
    assert response.status_code == 200
    return [json.loads(data) for _event_id, data in _parse_sse(response.text.splitlines())]


def test_case_parks_for_approval_then_sends_exactly_one_email(database, connector, make_worker):
    worker = make_worker([
        tool_call("send_email", DISPUTE_EMAIL, "call_send_1"),
        tool_call("schedule_follow_up", {"days_from_now": 10, "reason": "check Acme replied"}, "call_follow_up_1"),
        reply("Dispute sent. I'll check back in 10 days."),
    ])
    client = TestClient(create_app(database))

    case = client.post("/cases", json={"title": "Acme double charge", "details": "Acme billed me twice for one visit."}).json()
    worker.run_until_idle()

    pending = client.get(f"/cases/{case['id']}/approvals").json()
    assert len(pending) == 1, "the run should be parked on the email"
    assert pending[0]["action_requests"][0]["name"] == "send_email"
    with database.transaction() as session:
        assert session.scalars(select(OutboxMessage)).all() == [], "nothing may be queued before approval"
    assert connector.sent == []

    assert client.post(f"/approvals/{pending[0]['id']}", json={"decision": "approve", "source": "web"}).status_code == 202
    worker.run_until_idle()

    assert len(connector.sent) == 1
    assert connector.sent[0].subject == DISPUTE_EMAIL["subject"]
    with database.transaction() as session:
        assert session.scalars(select(OutboxMessage.status)).all() == ["sent"]
        assert session.scalars(select(Timer.status)).all() == ["scheduled"]

    events = stream_events(client, case["id"])
    kinds = [event["kind"] for event in events]
    for expected in ["case.created", "input.received", "approval.requested", "approval.decided",
                     "email.queued", "email.sent", "timer.scheduled", "run.parked", "run.finished"]:
        assert expected in kinds, f"missing {expected} in {kinds}"
    assert [event["seq"] for event in events] == list(range(1, len(events) + 1)), "seq must be gap-free"


def test_rejected_email_is_never_sent(database, connector, make_worker):
    worker = make_worker([
        tool_call("send_email", DISPUTE_EMAIL, "call_send_1"),
        reply("Understood, I won't send it. What should I change?"),
    ])
    client = TestClient(create_app(database))
    case = client.post("/cases", json={"title": "Acme", "details": "Acme billed me twice."}).json()
    worker.run_until_idle()

    approval_id = client.get(f"/cases/{case['id']}/approvals").json()[0]["id"]
    client.post(f"/approvals/{approval_id}", json={"decision": "reject", "message": "too harsh"})
    worker.run_until_idle()

    assert connector.sent == []
    with database.transaction() as session:
        assert session.get_one(Approval, approval_id).status == "rejected"
        assert session.scalars(select(OutboxMessage)).all() == []


def test_follow_up_timer_wakes_the_case(database, make_worker):
    worker = make_worker([
        tool_call("schedule_follow_up", {"days_from_now": 10, "reason": "check Acme replied"}, "call_follow_up_1"),
        reply("I'll check back in 10 days."),
        reply("No reply from Acme yet; drafting a follow-up."),
    ])
    client = TestClient(create_app(database))
    case = client.post("/cases", json={"title": "Acme", "details": "Please dispute Acme."}).json()
    worker.run_until_idle()

    assert fire_due_timers(database, now=utc_now() + timedelta(days=9)) == 0
    assert fire_due_timers(database, now=utc_now() + timedelta(days=11)) == 1
    worker.run_until_idle()

    events = stream_events(client, case["id"])
    timer_inputs = [event for event in events if event["kind"] == "input.received" and event["payload"]["kind"] == "timer_fired"]
    assert len(timer_inputs) == 1
    assert events[-1]["kind"] == "run.finished"
    assert any(event["payload"].get("text", "").startswith("No reply from Acme") for event in events)


def test_inbound_email_becomes_a_case_input(database, make_worker):
    worker = make_worker([reply("Noted."), reply("Acme says the duplicate was removed. Marking this won.")])
    client = TestClient(create_app(database))
    case = client.post("/cases", json={"title": "Acme", "details": "Dispute Acme please."}).json()
    worker.run_until_idle()

    response = client.post("/webhooks/email", json={
        "case_id": case["id"], "from_address": "billing@acme-health.example",
        "subject": "Re: dispute", "body": "We removed the duplicate $340 charge.",
    })
    assert response.status_code == 202
    worker.run_until_idle()

    kinds_and_sources = [(event["kind"], event["payload"].get("source")) for event in stream_events(client, case["id"])]
    assert ("input.received", "email") in kinds_and_sources


def test_the_agent_records_the_real_amount_and_what_it_needs_from_you(database, make_worker):
    case_id = make_case(database, title="Starz charged me $60", first_message="help")
    status = {"status": "needs_attention", "summary": "Cancelled. The form didn't work."}
    make_worker([
        tool_call("update_case_status", status | {"needed_from_user": "The email on your account.", "amount_at_stake": 69.99}, "s1"),
        tool_call("update_case_status", status, "s2"), reply("ok"),
    ]).run_until_idle()
    client = TestClient(create_app(database))
    assert client.get(f"/cases/{case_id}").json()["amount_at_stake"] == 69.99
    first, second = [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.CASE_STATUS_CHANGED]
    assert (first["needed_from_user"], first["amount_at_stake"]) == ("The email on your account.", 69.99)
    assert (second["needed_from_user"], second["amount_at_stake"]) == ("", 69.99)  # an amount left out stays
