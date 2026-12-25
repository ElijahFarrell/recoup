"""Case-level state changes shared by the API, the agent, the relay and the worker."""

from typing import Any

from sqlalchemy.orm import Session

from .constants import AgentMode, CaseStatus, CaseType, EventKind, InputKind, InputSource
from .events import append_event
from .models import Case


def open_case(
    session: Session, *, workspace_id: str, owner_id: str, title: str, case_type: CaseType, first_message: dict[str, Any] | None, source: InputSource,
    mode: AgentMode = AgentMode.AUTO, author_id: str | None = None,
) -> Case:
    """Open a case. A `first_message` ({"text": ..., "files": [...]}) puts its agent to work."""
    from .inbox import enqueue_input  # inbox imports this module for set_case_status

    case = Case(workspace_id=workspace_id, owner_id=owner_id, title=title, agent_type=case_type, mode=mode)
    session.add(case)
    session.flush()
    append_event(session, case.id, EventKind.CASE_CREATED, {"title": case.title, "agent_type": case.agent_type})
    if first_message:
        enqueue_input(session, case.id, InputKind.MESSAGE, first_message, source=source, author_id=author_id)
    return case


def amount_at_stake(case: Case) -> float | None:
    """In dollars."""
    return None if case.amount_cents is None else case.amount_cents / 100


def set_case_status(session: Session, case_id: str, status: CaseStatus, summary: str, *, needed_from_user: str = "") -> None:
    """Change where a case stands, and log it. The case's details panel shows all of it."""
    case = session.get_one(Case, case_id)
    case.status = status
    case.summary = summary
    append_event(session, case_id, EventKind.CASE_STATUS_CHANGED, {
        "status": status, "summary": summary, "needed_from_user": needed_from_user, "amount_at_stake": amount_at_stake(case),
    })


def set_case_mode(session: Session, case: Case, mode: AgentMode, source: InputSource) -> None:
    """Applies from the agent's next run. A draft already waiting still needs its answer."""
    if case.mode == mode:
        return
    case.mode = mode
    append_event(session, case.id, EventKind.CASE_MODE_CHANGED, {"mode": mode, "source": source})
