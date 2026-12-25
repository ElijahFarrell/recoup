"""Leases end to end: the background heartbeat, and a worker that loses its case mid-run.

The unit-level rules (expiry, heartbeat, fencing) are in tests/durability/.
"""

import time

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select

from recoup.constants import DEV_USER_ID
from recoup.agent import build_agent
from recoup.constants import DEV_USER_ID
from recoup.inbox import next_pending_input
from recoup.leases import LeaseKeeper, LeaseLost, claim_next_case
from recoup.models import Case, Event, InboxItem
from recoup.runner import run_input
from recoup.spending import SpendingMeter
from recoup.testing import make_case, reply, scripted_model, tool_call


def steal_lease(database, case_id: str) -> None:
    """Another worker takes the case over (as if our lease had expired)."""
    with database.transaction() as session:
        case = session.get_one(Case, case_id)
        case.lease_owner, case.lease_version = "worker_thief", case.lease_version + 1


def test_keeper_holds_the_case_past_its_lease_length(database):
    make_case(database, first_message="hi")
    with database.transaction() as session:
        claim = claim_next_case(session, "worker_a", lease_seconds=1)

    with LeaseKeeper(database, claim, lease_seconds=1, heartbeat_seconds=0.2) as keeper:
        time.sleep(1.5)  # longer than the lease: without heartbeats it would have expired
        with database.transaction() as session:
            assert claim_next_case(session, "worker_b", lease_seconds=1) is None
        keeper.raise_if_lost()


def test_keeper_notices_a_takeover(database):
    case_id = make_case(database, first_message="hi")
    with database.transaction() as session:
        claim = claim_next_case(session, "worker_a", lease_seconds=30)

    with LeaseKeeper(database, claim, lease_seconds=30, heartbeat_seconds=0.1) as keeper:
        steal_lease(database, case_id)
        deadline = time.monotonic() + 2
        while not keeper.lost.is_set() and time.monotonic() < deadline:
            time.sleep(0.05)
        with pytest.raises(LeaseLost):
            keeper.raise_if_lost()


def test_run_that_loses_its_lease_stops_and_writes_nothing_more(database):
    """Lease stolen between graph steps: the run stops, no run.finished, input stays pending."""
    case_id = make_case(database, first_message="hi")
    graph = build_agent(
        model=scripted_model([tool_call("get_case_overview", {}, "call_1"), reply("done")]),
        checkpointer=InMemorySaver(),
    )
    with database.transaction() as session:
        claim = claim_next_case(session, "worker_a", lease_seconds=30)
        item = next_pending_input(session, case_id)

    steps_seen = 0

    def lose_lease_after_first_step():
        nonlocal steps_seen
        steps_seen += 1
        if steps_seen == 1:
            steal_lease(database, case_id)

    with pytest.raises(LeaseLost):
        run_input(graph, database, claim, item, SpendingMeter(database, None, user_id=DEV_USER_ID), check_lease=lose_lease_after_first_step)

    with database.transaction() as session:
        kinds = session.scalars(select(Event.kind).where(Event.case_id == case_id)).all()
        assert "run.finished" not in kinds
        assert session.get_one(InboxItem, item.id).status == "pending"


def test_worker_that_loses_its_lease_leaves_the_input_for_the_new_owner(database, make_worker, monkeypatch):
    """Not a failure: no attempt counted, no run.failed, and the thief keeps the case."""
    import recoup.worker

    worker = make_worker([reply("hello")])
    case_id = make_case(database, first_message="hi")
    real_run_input = recoup.worker.run_input

    def run_input_after_a_takeover(graph, database_, claim, item, meter, **kwargs):
        steal_lease(database, case_id)
        return real_run_input(graph, database_, claim, item, meter, **kwargs)

    monkeypatch.setattr(recoup.worker, "run_input", run_input_after_a_takeover)
    assert worker.run_once() is True

    with database.transaction() as session:
        item = session.scalars(select(InboxItem).where(InboxItem.case_id == case_id)).one()
        assert (item.status, item.attempts) == ("pending", 0)
        kinds = session.scalars(select(Event.kind).where(Event.case_id == case_id)).all()
        assert "run.failed" not in kinds
        assert session.get_one(Case, case_id).lease_owner == "worker_thief"
