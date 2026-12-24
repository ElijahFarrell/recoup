"""Guided steps: things only the user can do, prepared so they take a minute.

A web form, a chat, a cancel button behind a login. The agent writes down where to go and the
words to paste; the user does it and says how it went, which wakes the agent. Steps live in the
event log: suggested by one event, finished by another.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .constants import EventKind, InputKind, InputSource, StepOutcome
from .events import append_event
from .inbox import enqueue_input, hold_or_release_step_answers
from .leases import Claim, assert_lease_held
from .models import Event


class UnknownStep(Exception):
    pass


class StepAlreadyFinished(Exception):
    pass


def suggest_step(session: Session, *, case_id: str, step_id: str, step: dict[str, Any], claim: Claim | None) -> None:
    assert_lease_held(session, claim)
    append_event(session, case_id, EventKind.STEP_SUGGESTED, {"step_id": step_id, **step}, dedupe_key=_suggested_key(step_id))


def finish_step(session: Session, *, case_id: str, step_id: str, outcome: StepOutcome, note: str | None, source: InputSource, author_id: str) -> None:
    """Record how a step went and wake the agent. The first answer wins."""
    suggested = _find(session, case_id, _suggested_key(step_id))
    if suggested is None:
        raise UnknownStep(step_id)
    if _find(session, case_id, _finished_key(step_id)) is not None:
        raise StepAlreadyFinished(step_id)
    answer = {"step_id": step_id, "outcome": outcome, "note": note}
    append_event(session, case_id, EventKind.STEP_FINISHED, answer, dedupe_key=_finished_key(step_id))
    enqueue_input(session, case_id, InputKind.STEP_FINISHED, {"title": suggested.payload["title"], **answer}, source=source, author_id=author_id)
    hold_or_release_step_answers(session, case_id)


def open_steps(session: Session, case_id: str) -> list[Event]:
    """Steps the user hasn't answered yet."""
    events = session.scalars(
        select(Event)
        .where(Event.case_id == case_id, Event.kind.in_([EventKind.STEP_SUGGESTED, EventKind.STEP_FINISHED, EventKind.STEP_REPLACED]))
        .order_by(Event.seq)
    ).all()
    answered = {event.payload["step_id"] for event in events if event.kind != EventKind.STEP_SUGGESTED}
    return [event for event in events if event.kind == EventKind.STEP_SUGGESTED and event.payload["step_id"] not in answered]


def close_steps(session: Session, case_id: str, steps: list[Event]) -> None:
    """The user wrote something instead of answering. Shares the answer's key, so a late Done is refused."""
    for step in steps:
        step_id = step.payload["step_id"]
        append_event(session, case_id, EventKind.STEP_REPLACED, {"step_id": step_id}, dedupe_key=_finished_key(step_id))


def _find(session: Session, case_id: str, dedupe_key: str) -> Event | None:
    return session.scalars(select(Event).where(Event.case_id == case_id, Event.dedupe_key == dedupe_key)).first()


def _suggested_key(step_id: str) -> str:
    return f"step_suggested:{step_id}"


def _finished_key(step_id: str) -> str:
    return f"step_finished:{step_id}"
