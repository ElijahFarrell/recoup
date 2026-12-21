"""Case-level state changes shared by the agent, the relay and the worker."""

from sqlalchemy.orm import Session

from .constants import CaseStatus, EventKind
from .events import append_event
from .models import Case


def set_case_status(session: Session, case_id: str, status: CaseStatus, summary: str) -> None:
    """Change a case's status and summary, and log it. The dashboard shows both."""
    case = session.get_one(Case, case_id)
    case.status = status
    case.summary = summary
    append_event(session, case_id, EventKind.CASE_STATUS_CHANGED, {"status": status, "summary": summary})
