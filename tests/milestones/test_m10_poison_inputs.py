"""Milestone 10: a failing input backs off between retries, and gives up visibly."""

from sqlalchemy import select

from recoup.inbox import MAX_INPUT_ATTEMPTS, mark_input_failed, next_pending_input
from recoup.leases import claim_next_case
from recoup.models import Case, Event, InboxItem
from recoup.testing import make_case


def test_failed_input_is_not_retried_immediately(database):
    case_id = make_case(database, first_message="hi")
    with database.transaction() as session:
        mark_input_failed(session, next_pending_input(session, case_id).id, "model API 529", claim=None)
    with database.transaction() as session:
        assert claim_next_case(session, "worker_a", lease_seconds=30) is None, "should wait before retrying"


def test_dead_input_flags_the_case(database):
    case_id = make_case(database, first_message="hi")
    with database.transaction() as session:
        item_id = session.scalars(select(InboxItem.id)).one()
    for _attempt in range(MAX_INPUT_ATTEMPTS):
        with database.transaction() as session:
            mark_input_failed(session, item_id, "boom", claim=None)

    with database.transaction() as session:
        assert session.get_one(InboxItem, item_id).status == "dead"
        assert session.get_one(Case, case_id).status == "needs_attention"
        assert session.scalars(select(Event).where(Event.kind == "input.dead_lettered")).first() is not None
