"""Thumbs up or down on something the agent said, for whoever runs Recoup to learn from.

They see the rating, the note, and which tools the agent had used. The case itself they only see if
its user shares it. That makes a copy up to the message in question: nothing from later on, no files,
and nothing about other cases. The feedback goes when its case does.
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .constants import EventKind, Rating
from .db import insert_once, utc_now
from .events import event_to_dict
from .models import Case, Event, Feedback, User

MAX_NOTE_CHARS = 2_000


class NothingToRate(Exception):
    """There is no such message from the agent."""


@dataclass(frozen=True)
class FeedbackFields:
    rating: Rating
    note: str
    share_case: bool


def give_feedback(session: Session, case: Case, user_id: str, event_seq: int, fields: FeedbackFields) -> Feedback:
    """Rate a message, or change your mind about it."""
    if session.scalar(select(Event.kind).where(Event.case_id == case.id, Event.seq == event_seq)) != EventKind.AGENT_MESSAGE:
        raise NothingToRate(event_seq)
    session.refresh(case, with_for_update=True)  # so the case can't be deleted in between
    feedback, _ = insert_once(
        session, Feedback(case_id=case.id, user_id=user_id, event_seq=event_seq, rating=fields.rating), *_identity(case.id, user_id, event_seq),
    )
    feedback.rating, feedback.note, feedback.updated_at = fields.rating, fields.note.strip(), utc_now()
    feedback.shared_events = _copy_of_case(session, case.id, event_seq) if fields.share_case else None
    return feedback


def take_back(session: Session, case: Case, user_id: str, event_seq: int) -> None:
    feedback = session.scalars(select(Feedback).where(*_identity(case.id, user_id, event_seq))).first()
    if feedback:
        session.delete(feedback)


def feedback_on(session: Session, case_id: str, user_id: str) -> list[Feedback]:
    return list(session.scalars(select(Feedback).where(Feedback.case_id == case_id, Feedback.user_id == user_id)))


def feedback_to_dict(feedback: Feedback) -> dict[str, Any]:
    return {"event_seq": feedback.event_seq, "rating": feedback.rating, "note": feedback.note, "share_case": feedback.shared_events is not None}


# ---------- for whoever runs Recoup ----------


def all_reports(session: Session) -> list[dict[str, Any]]:
    return [_report_to_dict(session, feedback) for feedback in session.scalars(select(Feedback).order_by(Feedback.updated_at.desc()))]


def load_report(session: Session, feedback_id: str) -> dict[str, Any] | None:
    feedback = session.get(Feedback, feedback_id)
    return _report_to_dict(session, feedback) | {"events": feedback.shared_events} if feedback else None


def _report_to_dict(session: Session, feedback: Feedback) -> dict[str, Any]:
    person = session.get(User, feedback.user_id)
    return {
        "id": feedback.id,
        "rating": feedback.rating,
        "note": feedback.note,
        "person": person.name or person.email if person else "",
        "case_type": session.get_one(Case, feedback.case_id).agent_type,
        "tools": _tools_before(session, feedback),
        "is_shared": feedback.shared_events is not None,
        "updated_at": feedback.updated_at.isoformat() + "Z",
    }


def _tools_before(session: Session, feedback: Feedback) -> list[str]:
    """The names of the tools the agent had used in that run. Never what it used them for."""
    events = session.scalars(
        select(Event).where(
            Event.case_id == feedback.case_id, Event.seq < feedback.event_seq, Event.kind.in_([EventKind.RUN_STARTED, EventKind.TOOL_CALLED])
        ).order_by(Event.seq.desc())
    )
    names: list[str] = []
    for event in events:
        if event.kind == EventKind.RUN_STARTED:
            break
        names.append(event.payload["name"])
    return names[::-1]


def _identity(case_id: str, user_id: str, event_seq: int):
    return Feedback.case_id == case_id, Feedback.user_id == user_id, Feedback.event_seq == event_seq


def _copy_of_case(session: Session, case_id: str, last_seq: int) -> list[dict[str, Any]]:
    events = session.scalars(select(Event).where(Event.case_id == case_id, Event.seq <= last_seq).order_by(Event.seq))
    return [event_to_dict(event) | {"payload": _without_files_and_other_cases(event.payload)} for event in events]


def _without_files_and_other_cases(payload: dict[str, Any]) -> dict[str, Any]:
    kept = {key: value for key, value in payload.items() if key not in ("files", "file_ids")}
    if files := payload.get("files"):
        kept["text"] = f"{payload.get('text', '')}\n[Attached, not shared: {', '.join(file['name'] for file in files)}]".strip()
    if "other_cases" in payload:
        kept["other_cases"] = []
    return kept
