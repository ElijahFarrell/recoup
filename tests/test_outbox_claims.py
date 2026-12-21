"""A real mailbox can't dedupe for us: one relay per email, and no resend when unsure."""

import threading
import time
from datetime import timedelta

from sqlalchemy import select

from recoup.constants import CaseStatus, OutboxStatus
from recoup.db import utc_now
from recoup.email import DeliveryUnknown, FakeEmailConnector
from recoup.models import Case, OutboxMessage
from recoup.outbox import deliver_pending, queue_email
from recoup.testing import make_case


class CountingConnector(FakeEmailConnector):
    """Sends every time it's asked, like Gmail. Slow enough for two relays to overlap."""

    def send(self, email, *, idempotency_key):
        time.sleep(0.1)
        self.receipts_by_key.clear()
        return super().send(email, idempotency_key=idempotency_key)


class UnsureConnector(FakeEmailConnector):
    def send(self, email, *, idempotency_key):
        raise DeliveryUnknown("connection reset")


def queue_one(database) -> str:
    case_id = make_case(database)
    with database.transaction() as session:
        queue_email(session, case_id=case_id, to_address="a@b.example", subject="s", body="b", idempotency_key="k", claim=None)
    return case_id


def row_and_case(database, case_id):
    with database.transaction() as session:
        return session.scalars(select(OutboxMessage)).one(), session.get_one(Case, case_id)


def test_two_relays_send_one_email(database):
    queue_one(database)
    connector = CountingConnector()
    relays = [threading.Thread(target=deliver_pending, args=(database, connector)) for _ in range(2)]
    for relay in relays:
        relay.start()
    for relay in relays:
        relay.join()
    assert len(connector.sent) == 1


def test_an_unsure_send_is_not_tried_again(database):
    case_id = queue_one(database)
    deliver_pending(database, UnsureConnector())
    working = FakeEmailConnector()
    deliver_pending(database, working)

    row, case = row_and_case(database, case_id)
    assert (row.status, working.sent) == (OutboxStatus.FAILED, [])
    assert case.status == CaseStatus.NEEDS_ATTENTION and "Sent folder" in case.summary


def test_a_relay_that_died_mid_send_is_noticed(database):
    case_id = queue_one(database)
    with database.transaction() as session:
        row = session.scalars(select(OutboxMessage)).one()
        row.status, row.sent_at = OutboxStatus.SENDING, utc_now() - timedelta(minutes=6)
    connector = FakeEmailConnector()
    deliver_pending(database, connector)

    row, case = row_and_case(database, case_id)
    assert (row.status, connector.sent, case.status) == (OutboxStatus.FAILED, [], CaseStatus.NEEDS_ATTENTION)
