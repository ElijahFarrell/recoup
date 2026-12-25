"""Who uses Recoup, and which cases they may see.

A case belongs to a workspace, and a person sees the cases of every workspace they're in. Today
that's always one: their own, made the first time they sign in.
"""

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from .db import insert_once
from .models import Case, User, Workspace, WorkspaceMember


def personal_workspace_id(user_id: str) -> str:
    """Worked out from the user's id, so signing in twice at once can't make two."""
    return f"ws_{user_id}"


def add_person(session: Session, *, user_id: str, email: str, name: str) -> User:
    """Make the person and their workspace, or update what we know about someone who's back."""
    user, _ = insert_once(session, User(id=user_id, email=email, name=name), User.id == user_id)
    user.email, user.name = email, name
    workspace_id = personal_workspace_id(user_id)
    insert_once(session, Workspace(id=workspace_id, name="Personal"), Workspace.id == workspace_id)
    insert_once(
        session, WorkspaceMember(workspace_id=workspace_id, user_id=user_id),
        WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id,
    )
    return user


def reads_reports(session: Session, user_id: str, reader_email: str) -> bool:
    """Whether this is who runs Recoup, and gets to read people's feedback."""
    user = session.get(User, user_id)
    return bool(reader_email) and user is not None and user.email.lower() == reader_email


def cases_seen_by(user_id: str) -> Select[tuple[Case]]:
    """Every read of a case for a person starts here. There is no other check."""
    return select(Case).where(Case.workspace_id.in_(select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user_id)))
