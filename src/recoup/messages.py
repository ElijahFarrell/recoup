"""What the user writes to a case. Writing is always enough: it settles whatever was waiting on them.

- "send it" while a draft waits approves the draft.
- Anything else withdraws the draft and closes open steps, and the agent works out what's next.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .approvals import ApprovalAlreadyDecided, decide, replace_pending
from .constants import ApprovalStatus, Decision, InputKind, InputSource
from .files import attach_files
from .inbox import enqueue_input
from .models import Approval, Case, InboxItem
from .steps import close_steps, open_steps

# Only wording that can't mean anything else. "Yes" or "ok" might answer a question instead,
# and a wrong guess here sends an email.
GO_AHEAD = {
    "send", "send it", "yes send it", "ok send it", "okay send it", "looks good send it", "go ahead and send it",
    "please send it", "approve", "approved", "approve it", "yes approve", "yes approve it",
}


def receive_message(session: Session, case: Case, text: str, *, file_ids: list[str], source: InputSource, author_id: str) -> InboxItem | None:
    """Queue a message for the agent. Returns None if it approved a draft instead."""
    waiting = session.scalars(select(Approval).where(Approval.case_id == case.id, Approval.status == ApprovalStatus.PENDING)).all()
    if len(waiting) == 1 and not file_ids and _is_go_ahead(text):
        try:
            decide(session, waiting[0].id, Decision.APPROVE, via=source, by=author_id)
            return None
        except ApprovalAlreadyDecided:
            pass  # another window got there first; the agent can answer the message

    steps = open_steps(session, case.id)
    payload = {
        "text": text,
        "files": attach_files(session, author_id, file_ids),
        "withdrew_draft": bool(waiting),
        "closed_steps": [step.payload["title"] for step in steps],
    }
    item = enqueue_input(session, case.id, InputKind.MESSAGE, payload, source=source, author_id=author_id)
    replace_pending(session, case.id)
    close_steps(session, case.id, steps)
    return item


def _is_go_ahead(text: str) -> bool:
    return " ".join(re.findall(r"[a-z']+", text.lower())) in GO_AHEAD
