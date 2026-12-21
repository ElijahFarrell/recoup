"""Milestone 3: a worker that lost its lease (a zombie) can't write anything.

The classic case: W1 freezes in a long GC pause, its lease expires, W2 takes over, then
W1 wakes up and carries on as if nothing happened.
"""

import pytest

from recoup.inbox import mark_input_done, next_pending_input
from recoup.leases import LeaseLost, claim_next_case
from recoup.models import Case, InboxItem, OutboxMessage
from recoup.outbox import queue_email
from recoup.testing import make_case


def zombie_claim(database):
    """Return (case_id, a claim that has since been superseded by another worker)."""
    case_id = make_case(database, first_message="hi")
    with database.transaction() as session:
        stale_claim = claim_next_case(session, "worker_1", lease_seconds=30)
    with database.transaction() as session:
        case = session.get_one(Case, case_id)
        case.lease_owner, case.lease_version = "worker_2", stale_claim.lease_version + 1
    return case_id, stale_claim


def test_zombie_cannot_mark_an_input_done(database):
    case_id, stale_claim = zombie_claim(database)
    with database.transaction() as session:
        item_id = next_pending_input(session, case_id).id

    with pytest.raises(LeaseLost), database.transaction() as session:
        mark_input_done(session, item_id, stale_claim)
    with database.transaction() as session:
        assert session.get_one(InboxItem, item_id).status == "pending"


def test_zombie_cannot_queue_an_email(database):
    case_id, stale_claim = zombie_claim(database)
    with pytest.raises(LeaseLost), database.transaction() as session:
        queue_email(session, case_id=case_id, to_address="a@b.example", subject="s", body="b",
                    idempotency_key="key-1", claim=stale_claim)
    with database.transaction() as session:
        assert session.query(OutboxMessage).count() == 0
