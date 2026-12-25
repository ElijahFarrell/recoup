"""Deleting removes everything, in our tables and elsewhere, and never touches anyone else's."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select

from recoup.api import create_app
from recoup.constants import DEV_USER_ID, DeletionKind, FactSource, FindingStatus
from recoup.db import Base, utc_now
from recoup.deletion import delete_account, delete_case
from recoup.files import keep_file
from recoup.models import Deletion, Finding, RememberedFact, Spending, UploadedFile, User
from recoup.people import add_person, personal_workspace_id
from recoup.testing import make_case, reply, tool_call

EMAIL = {"to_address": "billing@acme.example", "subject": "Double charge", "body": "Please refund $340. Sam"}
BUSY_STEP = [
    tool_call("schedule_follow_up", {"days_from_now": 3, "reason": "check"}, "c1"),
    tool_call("send_email", EMAIL, "c2"),
]


@pytest.fixture
def client(database) -> TestClient:
    return TestClient(create_app(database))


def rows_left(database) -> dict[str, int]:
    """Every table that still has something in it."""
    with database.transaction() as session:
        counts = {table.name: session.scalar(select(func.count()).select_from(table)) for table in Base.metadata.sorted_tables}
    return {name: count for name, count in counts.items() if count}


def test_a_deleted_case_leaves_only_the_record_that_it_was_deleted(database, make_worker, client):
    file_id = client.post("/files", params={"name": "bill.txt"}, content=b"cleaning $186").json()["id"]
    case_id = client.post("/cases", json={"title": "Dentist", "details": "They charged me twice", "file_ids": [file_id]}).json()["id"]
    checkpointer = InMemorySaver()
    worker = make_worker(BUSY_STEP, checkpointer=checkpointer)
    worker.run_until_idle()
    with database.transaction() as session:
        session.add(Finding(
            owner_id=DEV_USER_ID, merchant_key="d", merchant="D", case_type="general", title="t", reason="r",
            message_id="m", thread_id="t", received_at="", status=FindingStatus.OPENED, case_id=case_id,
        ))
    assert checkpointer.get_tuple({"configurable": {"thread_id": case_id}})

    assert client.delete(f"/cases/{case_id}").status_code == 204
    assert client.get(f"/cases/{case_id}").status_code == 404
    worker.run_until_idle()

    assert checkpointer.get_tuple({"configurable": {"thread_id": case_id}}) is None
    assert rows_left(database) == {"users": 1, "workspaces": 1, "workspace_members": 1, "spending": 2, "deletions": 1}
    with database.transaction() as session:
        record = session.scalars(select(Deletion)).one()
        assert (record.kind, record.subject_id, record.requested_by) == (DeletionKind.CASE, case_id, DEV_USER_ID)
        assert record.finished_at


def test_an_approved_email_does_not_go_out_after_its_case_was_deleted(database, make_worker, client, connector):
    case_id = make_case(database, first_message="hi")
    worker = make_worker([tool_call("send_email", EMAIL, "c1"), reply("Sent.")])
    worker.run_until_idle()
    approval_id = client.get(f"/cases/{case_id}/approvals").json()[0]["id"]
    client.post(f"/approvals/{approval_id}", json={"decision": "approve"})
    worker.run_next_case()
    client.delete(f"/cases/{case_id}")
    worker.run_until_idle()
    assert connector.sent == []


def test_deleting_a_case_while_its_email_goes_out_does_not_break_the_relay(database, make_worker, client, connector, monkeypatch):
    case_id = make_case(database, first_message="hi")
    worker = make_worker([tool_call("send_email", EMAIL, "c1"), reply("Sent.")])
    worker.run_until_idle()
    client.post(f"/approvals/{client.get(f'/cases/{case_id}/approvals').json()[0]['id']}", json={"decision": "approve"})
    worker.run_next_case()
    really_send = connector.send

    def delete_then_send(email, *, idempotency_key):
        client.delete(f"/cases/{case_id}")
        return really_send(email, idempotency_key=idempotency_key)

    monkeypatch.setattr(connector, "send", delete_then_send)
    worker.run_until_idle()
    assert client.get("/cases").json() == []


def test_a_worker_that_was_running_the_case_stops_and_its_last_checkpoint_goes_too(database, make_worker, client):
    case_id = make_case(database, first_message="hi")
    checkpointer = InMemorySaver()
    worker = make_worker(["Hello."], checkpointer=checkpointer)
    find_connected = worker.find_connected
    worker.find_connected = lambda owner_id: client.delete(f"/cases/{case_id}") and find_connected(owner_id)
    worker.run_next_case()
    assert client.get(f"/cases/{case_id}").status_code == 404
    with database.transaction() as session:
        record = session.scalars(select(Deletion)).one()
        assert record.not_before > utc_now() + timedelta(minutes=4)  # that run may still be writing


def test_a_file_that_another_case_uses_stays(database, client):
    def open_with(file_ids):
        return client.post("/cases", json={"title": "x", "details": "y", "file_ids": file_ids}).json()["id"]

    shared, only_mine = (client.post("/files", params={"name": "f.txt"}, content=content).json()["id"] for content in (b"a", b"b"))
    case_id = open_with([shared, only_mine])
    open_with([shared])
    client.delete(f"/cases/{case_id}")
    assert client.get(f"/files/{shared}").status_code == 200
    assert client.get(f"/files/{only_mine}").status_code == 404


def test_what_the_user_confirmed_is_remembered_without_the_case(database, client):
    case_id = make_case(database)
    workspace_id = personal_workspace_id(DEV_USER_ID)
    with database.transaction() as session:
        session.add(RememberedFact(workspace_id=workspace_id, text="Your insurer is BlueCross.", can_change=True, source=FactSource.SAID_IN_CASE, case_id=case_id, quote="I have BlueCross", confirmed_at=utc_now()))
        session.add(RememberedFact(workspace_id=workspace_id, text="Your dentist is Lakeside.", can_change=True, source=FactSource.OUTSIDE, case_id=case_id))
    client.delete(f"/cases/{case_id}")
    with database.transaction() as session:
        fact = session.scalars(select(RememberedFact)).one()
        assert (fact.text, fact.case_id, fact.quote) == ("Your insurer is BlueCross.", None, None)


def test_a_deleted_account_leaves_nothing_and_nobody_else_notices(database, make_worker):
    with database.transaction() as session:
        add_person(session, user_id="user_blair", email="blair@test", name="Blair")
        keep_file(session, owner_id="user_blair", name="hers.txt", content=b"hers")
        keep_file(session, owner_id=DEV_USER_ID, name="mine.txt", content=b"mine")
    make_case(database, first_message="hi")
    erased = []
    worker = make_worker(BUSY_STEP)
    worker.erase_elsewhere = erased.append
    worker.run_until_idle()
    with database.transaction() as session:
        delete_account(session, DEV_USER_ID)
    worker.run_until_idle()
    assert erased == [DEV_USER_ID]
    assert rows_left(database) == {"users": 1, "workspaces": 1, "workspace_members": 1, "files": 1, "spending": 2, "deletions": 2}
    with database.transaction() as session:
        assert session.scalars(select(User.id)).one() == session.scalars(select(UploadedFile.owner_id)).one() == "user_blair"


def test_a_service_that_is_down_is_tried_again_later(database, make_worker):
    outcomes = iter([ConnectionError("down"), None])

    def erase(user_id):
        if error := next(outcomes):
            raise error

    worker = make_worker([])
    worker.erase_elsewhere = erase
    with database.transaction() as session:
        delete_account(session, DEV_USER_ID)
    worker.run_until_idle()
    assert not worker._has_pending_work()
    with database.transaction() as session:
        record = session.scalars(select(Deletion)).one()
        assert record.finished_at is None
        record.not_before = utc_now()
    worker.run_until_idle()
    with database.transaction() as session:
        assert session.scalars(select(Deletion)).one().finished_at
