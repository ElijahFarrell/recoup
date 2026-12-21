"""The append-only event log: what interfaces stream, and the case's audit trail.

Each case has its own gap-free sequence (`seq`). SSE uses `seq` as the event id, so a
client that reconnects with `Last-Event-ID: 41` gets everything from seq 42 onward.
"""

from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from .db import Database, insert_once
from .models import Case, Event


def append_event(
    session: Session,
    case_id: str,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    dedupe_key: str | None = None,
) -> Event:
    """Append one event in the caller's transaction and return it.

    `seq` is max(seq) + 1 for the case. Locking the case row first makes appends to one case
    take turns on Postgres, so the API and a worker can't pick the same seq. (SQLite has one
    writer at a time anyway, and ignores FOR UPDATE.)

    With a `dedupe_key`, a replayed step gets the event it wrote the first time instead
    of a duplicate, and the log keeps no gap (the replay consumes no seq).
    """
    session.execute(select(Case.id).where(Case.id == case_id).with_for_update())
    current_max_seq = session.scalar(select(func.max(Event.seq)).where(Event.case_id == case_id))
    event = Event(
        case_id=case_id,
        seq=(current_max_seq or 0) + 1,
        kind=kind,
        payload=payload or {},
        dedupe_key=dedupe_key,
    )
    if dedupe_key is None:
        session.add(event)
        session.flush()
        return event
    event, _inserted = insert_once(session, event, Event.case_id == case_id, Event.dedupe_key == dedupe_key)
    return event


def has_event(session: Session, case_id: str, dedupe_key: str) -> bool:
    return bool(session.scalar(select(exists().where(Event.case_id == case_id, Event.dedupe_key == dedupe_key))))


def events_after(session: Session, case_id: str, after_seq: int, limit: int = 500) -> list[Event]:
    return list(
        session.scalars(
            select(Event)
            .where(Event.case_id == case_id, Event.seq > after_seq)
            .order_by(Event.seq)
            .limit(limit)
        )
    )


def event_to_dict(event: Event) -> dict[str, Any]:
    return {
        "case_id": event.case_id,
        "seq": event.seq,
        "kind": event.kind,
        "payload": event.payload,
        "created_at": event.created_at.isoformat() + "Z",
    }


def load_events_after(database: Database, case_id: str, after_seq: int) -> list[dict[str, Any]]:
    """Read helper for the SSE endpoint (runs in a thread)."""
    with database.transaction() as session:
        return [event_to_dict(event) for event in events_after(session, case_id, after_seq)]
