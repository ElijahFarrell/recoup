"""Milestone 2: a long run keeps its lease alive, and finds out promptly if it lost it."""

from datetime import timedelta

import pytest

from recoup.db import utc_now
from recoup.leases import LeaseLost, claim_next_case, heartbeat
from recoup.models import Case
from recoup.testing import make_case


def test_heartbeat_extends_the_lease(database):
    case_id = make_case(database, first_message="hi")
    with database.transaction() as session:
        claim = claim_next_case(session, "worker_a", lease_seconds=5)
    with database.transaction() as session:
        heartbeat(session, claim, lease_seconds=30)
    with database.transaction() as session:
        assert session.get_one(Case, case_id).lease_expires_at > utc_now() + timedelta(seconds=20)


def test_heartbeat_on_a_lost_lease_raises(database):
    case_id = make_case(database, first_message="hi")
    with database.transaction() as session:
        claim = claim_next_case(session, "worker_a", lease_seconds=30)
    with database.transaction() as session:  # another worker took over
        case = session.get_one(Case, case_id)
        case.lease_owner, case.lease_version = "worker_b", claim.lease_version + 1

    with pytest.raises(LeaseLost), database.transaction() as session:
        heartbeat(session, claim, lease_seconds=30)
