"""Milestone 7: the outbox relay survives provider errors, retries, and gives up visibly."""

from sqlalchemy import select

from recoup.email import FakeEmailConnector
from recoup.models import Case, Event, OutboxMessage
from recoup.outbox import MAX_SEND_ATTEMPTS, deliver_pending, queue_email
from recoup.testing import make_case


class FlakyConnector(FakeEmailConnector):
    def __init__(self, failures: int):
        super().__init__()
        self.failures_left = failures

    def send(self, email, *, idempotency_key):
        if self.failures_left > 0:
            self.failures_left -= 1
            raise ConnectionError("provider timed out")
        return super().send(email, idempotency_key=idempotency_key)


def queue_one(database) -> str:
    case_id = make_case(database)
    with database.transaction() as session:
        queue_email(session, case_id=case_id, to_address="a@b.example", subject="s", body="b",
                    idempotency_key="key-1", claim=None)
    return case_id


def test_a_failed_send_is_retried(database):
    queue_one(database)
    connector = FlakyConnector(failures=1)

    deliver_pending(database, connector)  # must not raise
    with database.transaction() as session:
        message = session.scalars(select(OutboxMessage)).one()
        assert (message.status, message.attempts) == ("pending", 1)
        assert session.scalars(select(Event).where(Event.kind == "email.send_failed")).first() is not None

    deliver_pending(database, connector)
    assert len(connector.sent) == 1


def test_a_send_that_keeps_failing_needs_attention(database):
    case_id = queue_one(database)
    connector = FlakyConnector(failures=100)
    for _attempt in range(MAX_SEND_ATTEMPTS):
        deliver_pending(database, connector)

    with database.transaction() as session:
        assert session.scalars(select(OutboxMessage.status)).one() == "failed"
        assert session.get_one(Case, case_id).status == "needs_attention"
