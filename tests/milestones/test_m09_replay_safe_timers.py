"""Milestone 9: a replayed schedule_follow_up step schedules one timer, not two."""

from datetime import timedelta

from sqlalchemy import func, select

from recoup.db import utc_now
from recoup.models import Timer
from recoup.testing import make_case
from recoup.timers import schedule_timer


def test_same_key_schedules_one_timer(database):
    case_id = make_case(database)
    for _replay in range(2):
        with database.transaction() as session:
            schedule_timer(session, case_id=case_id, due_at=utc_now() + timedelta(days=10), kind="follow_up",
                           payload={"reason": "check reply"}, idempotency_key="key-1", claim=None)
    with database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(Timer)) == 1
