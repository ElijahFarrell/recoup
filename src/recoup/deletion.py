"""Deleting a case or a whole account.

It happens in two steps, because not everything is in our own tables:

1. `delete_case` and `delete_account` remove every row in one transaction. From then on it's gone
   for the user, and a worker still running the case loses its lease and stops.
2. `finish_deletions` removes what's elsewhere: LangGraph's checkpoints, and for an account the
   connected accounts, Slack, the browser's saved sign-ins and the login. A worker does this right after,
   and tries again until it worked.

What stays is one row in `deletions`: what kind of thing, its id, when it was asked for and when it
was finished. That shows we did it, and says nothing about what was in it.
"""

import logging
from collections.abc import Callable
from datetime import timedelta

from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .constants import DeletionKind, EventKind
from .db import Database, utc_now
from .models import (
    Approval,
    Case,
    ConnectedEmail,
    Deletion,
    EditedPlaybook,
    Event,
    Feedback,
    Finding,
    InboxItem,
    LiveReply,
    OutboxMessage,
    ReceivedEmail,
    RememberedFact,
    SlackThread,
    Timer,
    UploadedFile,
    User,
    Workspace,
    WorkspaceMember,
)
from .people import personal_workspace_id

logger = logging.getLogger("recoup.deletion")

CASE_TABLES = (SlackThread, LiveReply, Event, InboxItem, Timer, Approval, OutboxMessage, ReceivedEmail, Finding, Feedback)

# A run that was going may save one more checkpoint before it notices. Vercel ends any run within this.
LONGEST_RUN = timedelta(minutes=5)
RETRY_AFTER = timedelta(minutes=10)


def delete_case(session: Session, case: Case, *, requested_by: str) -> None:
    # Everything a worker writes touches the case's row first, so holding it keeps them all out.
    session.refresh(case, with_for_update=True)
    now = utc_now()
    is_running = case.lease_expires_at is not None and case.lease_expires_at > now
    session.add(Deletion(
        kind=DeletionKind.CASE, subject_id=case.id, requested_by=requested_by, not_before=now + LONGEST_RUN if is_running else now,
    ))
    _delete_files_only_used_by(session, case)
    # What it learned about the user belongs to them, not to the case. They forget that in Settings.
    session.execute(delete(RememberedFact).where(RememberedFact.case_id == case.id, RememberedFact.confirmed_at.is_(None)))
    session.execute(update(RememberedFact).where(RememberedFact.case_id == case.id).values(case_id=None, quote=None))
    for table in CASE_TABLES:
        session.execute(delete(table).where(table.case_id == case.id))
    session.delete(case)
    session.flush()


def delete_account(session: Session, user_id: str) -> None:
    """Everything of one person: their own workspace and all that's in it."""
    workspace_id = personal_workspace_id(user_id)
    for case in session.scalars(select(Case).where(Case.workspace_id == workspace_id)).all():
        delete_case(session, case, requested_by=user_id)
    session.add(Deletion(kind=DeletionKind.ACCOUNT, subject_id=user_id, requested_by=user_id, not_before=utc_now()))
    session.execute(delete(Finding).where(Finding.owner_id == user_id))
    session.execute(delete(UploadedFile).where(UploadedFile.owner_id == user_id))
    session.execute(delete(ConnectedEmail).where(ConnectedEmail.owner_id == user_id))
    for table in (RememberedFact, EditedPlaybook, WorkspaceMember):
        session.execute(delete(table).where(table.workspace_id == workspace_id))
    session.execute(delete(Workspace).where(Workspace.id == workspace_id))
    session.execute(delete(User).where(User.id == user_id))


def finish_deletions(database: Database, checkpointer: BaseCheckpointSaver, erase_elsewhere: Callable[[str], None]) -> int:
    """Remove what's outside our tables. `erase_elsewhere(user_id)` does an account's other services.

    Every part can be repeated: deleting something that's already gone counts as done.
    """
    with database.transaction() as session:
        due = session.scalars(select(Deletion).where(is_due())).all()
    finished_count = 0
    for deletion in due:
        try:
            if deletion.kind == DeletionKind.CASE:
                checkpointer.delete_thread(deletion.subject_id)
            else:
                erase_elsewhere(deletion.subject_id)
        except Exception:
            logger.exception("deletion %s isn't finished; trying again later", deletion.id)
            changes = {"not_before": utc_now() + RETRY_AFTER}
        else:
            changes = {"finished_at": utc_now()}
            finished_count += 1
        with database.transaction() as session:
            session.execute(update(Deletion).where(Deletion.id == deletion.id).values(**changes))
    return finished_count


def is_due():
    """SQL condition: a deletion a worker can finish now."""
    return Deletion.finished_at.is_(None) & (Deletion.not_before <= utc_now())


def _delete_files_only_used_by(session: Session, case: Case) -> None:
    """One message can open several cases, and they share its files."""
    other_case_ids = session.scalars(select(Case.id).where(Case.owner_id == case.owner_id, Case.id != case.id)).all()
    unused = _file_ids_in(session, [case.id]) - _file_ids_in(session, other_case_ids)
    session.execute(delete(UploadedFile).where(UploadedFile.owner_id == case.owner_id, UploadedFile.id.in_(unused)))


def _file_ids_in(session: Session, case_ids: list[str]) -> set[str]:
    """What the user attached, and what the agent opened in a connected account."""
    attached = session.scalars(select(InboxItem.payload).where(InboxItem.case_id.in_(case_ids)))
    opened = session.scalars(select(Event.payload).where(Event.case_id.in_(case_ids), Event.kind == EventKind.TOOL_RESULT))
    return {file["id"] for payload in attached for file in payload.get("files", [])} | {
        file_id for payload in opened for file_id in payload.get("file_ids", [])
    }
