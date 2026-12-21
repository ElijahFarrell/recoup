"""Milestone 4: a replayed send_email step queues the email once, not twice."""

from sqlalchemy import func, select

from recoup.models import Event, OutboxMessage
from recoup.outbox import idempotency_key_for, queue_email
from recoup.testing import make_case


def test_same_key_queues_one_email(database):
    case_id = make_case(database)
    key = idempotency_key_for(case_id, "call_send_1")
    rows = []
    for _replay in range(2):
        with database.transaction() as session:
            rows.append(queue_email(session, case_id=case_id, to_address="billing@acme.example",
                                    subject="Dispute", body="...", idempotency_key=key, claim=None).id)

    assert rows[0] == rows[1], "the replay should get the original row back"
    with database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(OutboxMessage)) == 1
        assert session.scalar(select(func.count()).select_from(Event).where(Event.kind == "email.queued")) == 1
