"""Milestone 1: a crashed worker's case gets picked up again once its lease expires."""

from datetime import timedelta

from recoup.db import utc_now
from recoup.leases import claim_next_case
from recoup.models import Case
from recoup.testing import make_case


def hold_lease(database, case_id: str, owner: str, expires_in: timedelta, version: int) -> None:
    with database.transaction() as session:
        case = session.get_one(Case, case_id)
        case.lease_owner, case.lease_expires_at, case.lease_version = owner, utc_now() + expires_in, version


def test_expired_lease_is_claimed_with_a_new_version(database):
    case_id = make_case(database, first_message="hi")
    hold_lease(database, case_id, "worker_that_crashed", expires_in=timedelta(seconds=-5), version=3)

    with database.transaction() as session:
        claim = claim_next_case(session, "worker_b", lease_seconds=30)

    assert claim is not None and claim.case_id == case_id
    assert claim.lease_version == 4, "every claim must bump the fencing token"


def test_live_lease_is_not_stolen(database):
    case_id = make_case(database, first_message="hi")
    hold_lease(database, case_id, "worker_a", expires_in=timedelta(seconds=20), version=1)

    with database.transaction() as session:
        assert claim_next_case(session, "worker_b", lease_seconds=30) is None
