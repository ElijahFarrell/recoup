"""Durable timers: "follow up in 10 days" as a row, not a sleeping process.

`fire_due_timers` turns due timers into `timer_fired` inputs in the case inbox. Locally the
worker loop calls it; on Vercel a daily cron does (see vercel_app.py), and so does any new input.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .constants import EventKind, InputKind, InputSource, TimerKind, TimerStatus
from .db import Database, insert_once, utc_now
from .events import append_event
from .inbox import enqueue_input
from .leases import Claim, assert_lease_held
from .models import Timer


def schedule_timer(
    session: Session,
    *,
    case_id: str,
    due_at: datetime,
    kind: TimerKind,
    payload: dict[str, Any],
    idempotency_key: str | None,
    claim: Claim | None,
) -> Timer:
    """Schedule a timer once per idempotency key; a replayed step gets the original back.

    Note the replay keeps the *original* due date: a step replayed tomorrow doesn't push
    the follow-up a day later.
    """
    assert_lease_held(session, claim)
    timer = Timer(case_id=case_id, due_at=due_at, kind=kind, payload=payload, idempotency_key=idempotency_key)
    if idempotency_key is None:
        session.add(timer)
        session.flush()
    else:
        timer, inserted = insert_once(session, timer, Timer.idempotency_key == idempotency_key)
        if not inserted:
            return timer
    append_event(
        session, case_id, EventKind.TIMER_SCHEDULED, {"timer_id": timer.id, "kind": kind, "due_at": due_at.isoformat() + "Z", **payload}
    )
    return timer


def fire_due_timers(database: Database, now: datetime | None = None) -> int:
    """Move due timers into their case inboxes. Returns how many fired.

    Each timer flips scheduled → fired in the same transaction that enqueues its input, so
    a crash can't fire it without queueing it, or queue it without marking it fired.
    """
    now = now or utc_now()
    fired_count = 0
    with database.transaction() as session:
        due_timers = session.scalars(
            select(Timer).where(Timer.status == TimerStatus.SCHEDULED, Timer.due_at <= now).order_by(Timer.due_at).limit(100)
        ).all()
        for timer in due_timers:
            timer.status = TimerStatus.FIRED
            timer.fired_at = now
            enqueue_input(
                session,
                timer.case_id,
                InputKind.TIMER_FIRED,
                {"timer_id": timer.id, "timer_kind": timer.kind, **timer.payload},
                source=InputSource.SCHEDULER,
            )
            fired_count += 1
    return fired_count
