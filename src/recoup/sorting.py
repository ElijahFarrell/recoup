"""A new case's first stop: the orchestrator picks its type before the case agent sees it."""

from sqlalchemy.orm import Session

from .cases import open_case
from .constants import AgentMode, CaseType, EventKind, InputKind, InputSource
from .db import Database
from .events import append_event
from .files import model_content
from .leases import Claim, assert_lease_held
from .models import Case, InboxItem
from .orchestrator import Orchestrator, Problem
from .spending import SpendingMeter


def sort_new_case(database: Database, claim: Claim, item: InboxItem, orchestrator: Orchestrator | None, meter: SpendingMeter) -> InboxItem:
    """Give an unsorted case its type and title. Returns the input to run.

    A message with several problems becomes several cases. Each gets the user's whole message,
    in their own words, plus which part of it is its job. Everything is one transaction, so a
    crash leaves either an unsorted case or a finished sort.
    """
    with database.transaction() as session:
        if session.get_one(Case, claim.case_id).agent_type != CaseType.UNSORTED or item.kind != InputKind.MESSAGE:
            return item
    text = item.payload["text"]
    files = item.payload.get("files", [])
    file_blocks = model_content(database, [file["id"] for file in files])
    problems = orchestrator.sort_problem(text, [block for blocks in file_blocks.values() for block in blocks], meter) if orchestrator else []

    with database.transaction() as session:
        assert_lease_held(session, claim)
        case = session.get_one(Case, claim.case_id)
        if not problems:
            _record_sort(session, case, CaseType.GENERAL, [])
            return item
        mine, *others = problems
        case.title = mine.title
        other_cases = [_open_sibling(session, case, problem, item) for problem in others]
        _record_sort(session, case, mine.case_type, other_cases)
        item = session.get_one(InboxItem, item.id)
        if others:
            item.payload = item.payload | {"handle_only": mine.title}
        return item


def _open_sibling(session: Session, case: Case, problem: Problem, item: InboxItem) -> Case:
    return open_case(
        session, workspace_id=case.workspace_id, owner_id=case.owner_id, title=problem.title, case_type=problem.case_type,
        mode=AgentMode(case.mode), first_message=item.payload | {"handle_only": problem.title}, source=InputSource(item.source), author_id=item.author_id,
    )


def _record_sort(session: Session, case: Case, case_type: CaseType, other_cases: list[Case]) -> None:
    case.agent_type = case_type
    append_event(
        session, case.id, EventKind.CASE_SORTED,
        {"title": case.title, "agent_type": case_type, "other_cases": [{"id": other.id, "title": other.title} for other in other_cases]},
    )
