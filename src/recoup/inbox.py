"""The case inbox: one ordered queue of inputs per case.

Every interface (web, CLI, inbound email) and the scheduler only ever *append* here.
Workers take inputs one at a time, oldest first, and mark each done only after the agent
run for it finished. A crash mid-run leaves the input pending, so it gets retried.
"""

from datetime import timedelta
from typing import Any

from sqlalchemy import exists, func, select, update
from sqlalchemy.orm import Session

from .cases import set_case_status
from .constants import ApprovalStatus, CaseStatus, EventKind, InboxStatus, InputKind, InputSource
from .db import Database, utc_now
from .events import append_event
from .leases import Claim, assert_lease_held
from .models import Approval, Case, InboxItem
from .spending import LimitReached, SpendingLimits, check_limits

MAX_INPUT_ATTEMPTS = 3
# Every input is an agent run, and runs cost money. Far above what a person needs in a day.
MAX_INPUTS_PER_DAY = 100
MAX_CASES_PER_DAY = 100
FIRST_RETRY_DELAY = timedelta(seconds=30)  # then 60s, 120s, ...


class DailyLimitReached(Exception):
    pass


def enqueue_input(
    session: Session,
    case_id: str,
    kind: InputKind,
    payload: dict[str, Any],
    *,
    source: InputSource,
    author_id: str | None = None,
) -> InboxItem:
    """`author_id`: the person this came from. Timers and incoming email have none, and no limit."""
    if author_id and _inputs_today(session, author_id) >= MAX_INPUTS_PER_DAY:
        raise DailyLimitReached(author_id)
    item = InboxItem(case_id=case_id, kind=kind, payload=payload, source=source, author_id=author_id)
    session.add(item)
    session.flush()
    append_event(session, case_id, EventKind.INPUT_RECEIVED, {"inbox_id": item.id, "kind": kind, "source": source, **payload})
    return item


def check_daily_cases(session: Session, owner_id: str) -> None:
    """A case without a message costs nothing to run, but it does fill the database."""
    since = utc_now() - timedelta(days=1)
    if session.scalar(select(func.count()).where(Case.owner_id == owner_id, Case.created_at > since)) >= MAX_CASES_PER_DAY:
        raise DailyLimitReached(owner_id)


def _inputs_today(session: Session, author_id: str) -> int:
    since = utc_now() - timedelta(days=1)
    return session.scalar(select(func.count()).where(InboxItem.author_id == author_id, InboxItem.created_at > since))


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
    session.flush()
    hold_or_release_step_answers(session, item.case_id)


def hold_or_release_step_answers(session: Session, case_id: str) -> None:
    """Keep step answers out of the queue while an approval is waiting, and let them in once it's settled.

    A new input starts a new turn, which withdraws the draft the case is paused on. Ticking off
    "cancel the subscription" shouldn't cost the user the refund email waiting next to it.
    Called when a step is answered and after every finished input, so nothing stays held.
    """
    is_waiting = session.scalar(select(exists().where(Approval.case_id == case_id, Approval.status == ApprovalStatus.PENDING)))
    before, after = (InboxStatus.PENDING, InboxStatus.HELD) if is_waiting else (InboxStatus.HELD, InboxStatus.PENDING)
    session.execute(
        update(InboxItem)
        .where(InboxItem.case_id == case_id, InboxItem.kind == InputKind.STEP_FINISHED, InboxItem.status == before)
        .values(status=after)
    )


def pause_input(session: Session, inbox_id: int, reached: LimitReached, claim: Claim | None) -> None:
    """Stop here until there's money again. This isn't a failed attempt.

    The run stays half done at its last checkpoint, so nothing else may run on the case before it:
    a case with a paused input can't be claimed (leases.claim_next_case).
    """
    assert_lease_held(session, claim)
    item = session.get_one(InboxItem, inbox_id)
    item.status = InboxStatus.PAUSED
    append_event(
        session, item.case_id, EventKind.RUN_PAUSED,
        {"inbox_id": item.id, "limit": reached.limit, "renews_at": reached.renews_at.isoformat() + "Z"},
    )


def resume_paused_inputs(database: Database, limits: SpendingLimits | None) -> None:
    """Put paused inputs back in the queue for everyone who can spend again."""
    with database.transaction() as session:
        is_paused = InboxItem.status == InboxStatus.PAUSED
        for owner_id in session.scalars(select(Case.owner_id).distinct().join(InboxItem, InboxItem.case_id == Case.id).where(is_paused)).all():
            try:
                check_limits(session, owner_id, limits)
            except LimitReached:
                continue
            owned_cases = select(Case.id).where(Case.owner_id == owner_id)
            session.execute(
                update(InboxItem).where(is_paused, InboxItem.case_id.in_(owned_cases))
                .values(status=InboxStatus.PENDING).execution_options(synchronize_session=False)
            )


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
        f"Recoup couldn't process an input ({item.kind}) after {item.attempts} tries.",
    )
