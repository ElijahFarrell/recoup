"""The case inbox: one ordered queue of inputs per case.

Every interface (web, CLI, inbound email) and the scheduler only ever *append* here.
Workers take inputs one at a time, oldest first, and mark each done only after the agent
run for it finished. A crash mid-run leaves the input pending, so it gets retried.
"""

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .cases import set_case_status
from .constants import CaseStatus, EventKind, InboxStatus, InputKind, InputSource
from .db import utc_now
from .events import append_event
from .leases import Claim, assert_lease_held
from .models import InboxItem

MAX_INPUT_ATTEMPTS = 3
FIRST_RETRY_DELAY = timedelta(seconds=30)  # then 60s, 120s, ...


def enqueue_input(
    session: Session,
    case_id: str,
    kind: InputKind,
    payload: dict[str, Any],
    *,
    source: InputSource,
) -> InboxItem:
    item = InboxItem(case_id=case_id, kind=kind, payload=payload, source=source)
    session.add(item)
    session.flush()
    append_event(session, case_id, EventKind.INPUT_RECEIVED, {"inbox_id": item.id, "kind": kind, "source": source, **payload})
    return item


def next_pending_input(session: Session, case_id: str) -> InboxItem | None:
    return session.scalars(
        select(InboxItem)
        .where(InboxItem.case_id == case_id, InboxItem.status == InboxStatus.PENDING)
        .order_by(InboxItem.id)
        .limit(1)
    ).first()


def mark_input_done(session: Session, inbox_id: int, claim: Claim | None) -> None:
    assert_lease_held(session, claim)
    item = session.get_one(InboxItem, inbox_id)
    item.status = InboxStatus.DONE
    item.processed_at = utc_now()


def mark_input_failed(session: Session, inbox_id: int, error: str, claim: Claim | None) -> None:
    """Record a failed attempt. The input stays pending but waits before its next try
    (30s, then 60s, ...), so a flaky model API isn't hammered. After MAX_INPUT_ATTEMPTS it
    goes dead: skipped from now on, and flagged on the case so a human sees it.

    While an input waits, its case's later inputs wait too: a case's inputs always run in
    order (see leases.claim_next_case).
    """
    assert_lease_held(session, claim)
    item = session.get_one(InboxItem, inbox_id)
    item.attempts += 1
    item.last_error = error[:2000]
    if item.attempts < MAX_INPUT_ATTEMPTS:
        item.not_before = utc_now() + FIRST_RETRY_DELAY * 2 ** (item.attempts - 1)
        return
    item.status = InboxStatus.DEAD
    append_event(
        session, item.case_id, EventKind.INPUT_DEAD_LETTERED,
        {"inbox_id": item.id, "kind": item.kind, "attempts": item.attempts, "error": item.last_error},
    )
    set_case_status(
        session, item.case_id, CaseStatus.NEEDS_ATTENTION,
        f"Chase couldn't process an input ({item.kind}) after {item.attempts} tries.",
    )
