"""Who may run a case right now.

A case is never assigned to a worker. A worker *leases* it for a few seconds, runs its
pending inputs, and releases it. All state lives in Postgres and the checkpointer, so any
worker can pick up any case.

`lease_version` is the fencing token: it goes up on every claim. A worker that lost its
lease (crashed, or frozen long enough for the lease to expire) still holds the old
version, and every write it attempts with that version fails.

How the pieces fit:
- `claim_next_case` takes a case nobody holds *or* whose lease has expired (a dead worker
  stops heartbeating, so its lease runs out; no reaper process needed).
- `LeaseKeeper` heartbeats on a background thread while the worker runs the agent, so one
  slow model call doesn't cost the case. If a renewal finds the lease gone, it raises a
  flag the runner checks between graph steps.
- `assert_lease_held` is the fence: the first statement of every worker write
  transaction. It touches the case row *only if* this claim still holds it, so the check
  and the write commit atomically (on Postgres, the row lock it takes makes a concurrent
  takeover wait until we commit).

Times come from the worker's clock (`utc_now`). That assumes worker clocks agree to well
within a lease period; NTP gives you milliseconds, the lease is 30s.
"""

import logging
import threading
import time
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import ColumnElement, exists, or_, select, update
from sqlalchemy.orm import Session, aliased

from .constants import InboxStatus
from .db import Database, utc_now
from .models import Case, InboxItem

logger = logging.getLogger("recoup.leases")


class LeaseLost(Exception):
    """This worker's lease on the case is gone: another worker has (or may have) taken over."""


@dataclass(frozen=True)
class Claim:
    case_id: str
    worker_id: str
    lease_version: int


def claim_next_case(session: Session, worker_id: str, lease_seconds: int) -> Claim | None:
    """Lease one case that has pending inputs, or return None.

    A case is claimable when nobody holds it or its lease has expired. The UPDATE repeats
    that condition, so it's a compare-and-set: of two workers racing for the same case,
    only one UPDATE matches a row. Works the same on SQLite and Postgres.

    Every claim bumps `lease_version`, the fencing token, including takeovers of an
    expired lease. That's what lets `assert_lease_held` tell the new owner from a zombie.

    Postgres speed-up (M11): pick the candidate with FOR UPDATE SKIP LOCKED, so workers
    don't all race for the same few rows.
    """
    now = utc_now()
    is_claimable = or_(Case.lease_owner.is_(None), Case.lease_expires_at < now)
    is_pending = (InboxItem.case_id == Case.id) & (InboxItem.status == InboxStatus.PENDING)
    has_pending_input = exists().where(is_pending)
    is_paused = has_paused_input(Case.id)
    # A failed input waiting out its backoff holds up the whole case: inputs run in order.
    is_backing_off = exists().where(is_pending, InboxItem.not_before > now)
    candidate_ids = session.scalars(
        select(Case.id).where(has_pending_input, ~is_backing_off, ~is_paused, is_claimable).order_by(Case.updated_at).limit(5)
    ).all()

    for case_id in candidate_ids:
        claimed_version = session.execute(
            update(Case)
            .where(Case.id == case_id, is_claimable)
            .values(
                lease_owner=worker_id,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                lease_version=Case.lease_version + 1,
            )
            .returning(Case.lease_version)
        ).scalar_one_or_none()
        if claimed_version is not None:
            return Claim(case_id=case_id, worker_id=worker_id, lease_version=claimed_version)
    return None


def has_paused_input(case_id: ColumnElement[str]) -> ColumnElement[bool]:
    """SQL condition: a spending limit stopped this case halfway through an input."""
    paused = aliased(InboxItem)
    return exists().where(paused.case_id == case_id, paused.status == InboxStatus.PAUSED)


def _held_by(claim: Claim):
    """WHERE clause: the case row is still leased to exactly this claim."""
    return (
        (Case.id == claim.case_id)
        & (Case.lease_owner == claim.worker_id)
        & (Case.lease_version == claim.lease_version)
    )


def heartbeat(session: Session, claim: Claim, lease_seconds: int) -> None:
    """Push the lease's expiry forward, if this claim still holds it. Raises LeaseLost if not.

    Extending an already-expired lease is fine as long as nobody claimed it in between:
    any claim would have bumped the version, and this UPDATE would match nothing.
    """
    renewed = session.execute(
        update(Case).where(_held_by(claim)).values(lease_expires_at=utc_now() + timedelta(seconds=lease_seconds))
    )
    if renewed.rowcount != 1:
        raise LeaseLost(f"{claim.worker_id} lost case {claim.case_id} (version {claim.lease_version})")


def assert_lease_held(session: Session, claim: Claim | None) -> None:
    """The fence. Raise LeaseLost unless `claim` still holds its case at `claim.lease_version`.

    Call it first in the transaction that makes the write. It's an UPDATE rather than a
    SELECT on purpose: the write lock it takes on the case row is held until commit, so a
    takeover can't slip in between this check and the caller's write. (A plain SELECT
    under READ COMMITTED would let one in.) The update changes nothing visible.

    `claim=None` means the write isn't made by a worker (the API, for example) and needs
    no fence.
    """
    if claim is None:
        return
    touched = session.execute(update(Case).where(_held_by(claim)).values(lease_version=Case.lease_version))
    if touched.rowcount != 1:
        raise LeaseLost(f"{claim.worker_id} no longer holds case {claim.case_id} at version {claim.lease_version}")


class LeaseKeeper:
    """Heartbeats a claim on a background thread while the worker runs the agent.

        with LeaseKeeper(database, claim, lease_seconds=30, heartbeat_seconds=10) as keeper:
            ...
            keeper.raise_if_lost()   # between graph steps

    The thread can't interrupt a model call in progress. It only raises a flag, and the
    runner stops at the next step. Anything a zombie tries to write before then is still
    stopped by the fence, so the flag is about stopping promptly, not about safety.

    If renewals keep failing for other reasons (the database is unreachable), the keeper
    can't know whether the lease survived, so once a full lease period passes without a
    successful renewal it assumes the worst and marks the lease lost.
    """

    def __init__(self, database: Database, claim: Claim, *, lease_seconds: int, heartbeat_seconds: float):
        self.database = database
        self.claim = claim
        self.lease_seconds = lease_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self.lost = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._renew_until_stopped, name=f"lease-{claim.case_id}", daemon=True)

    def __enter__(self) -> "LeaseKeeper":
        self._thread.start()
        return self

    def __exit__(self, *exc_info) -> None:
        self._stop.set()
        self._thread.join()

    def raise_if_lost(self) -> None:
        if self.lost.is_set():
            raise LeaseLost(f"{self.claim.worker_id} lost case {self.claim.case_id} (heartbeat)")

    def _renew_until_stopped(self) -> None:
        last_renewed_at = time.monotonic()
        while not self._stop.wait(self.heartbeat_seconds):
            try:
                with self.database.transaction() as session:
                    heartbeat(session, self.claim, self.lease_seconds)
                last_renewed_at = time.monotonic()
            except LeaseLost:
                logger.warning("lease lost: %s on case %s", self.claim.worker_id, self.claim.case_id)
                self.lost.set()
                return
            except Exception:
                logger.exception("heartbeat failed for case %s", self.claim.case_id)
                if time.monotonic() - last_renewed_at >= self.lease_seconds:
                    self.lost.set()
                    return


def release(session: Session, claim: Claim) -> None:
    """Give the case back. Only clears a lease this claim still holds."""
    session.execute(
        update(Case)
        .where(Case.id == claim.case_id, Case.lease_owner == claim.worker_id, Case.lease_version == claim.lease_version)
        .values(lease_owner=None, lease_expires_at=None)
    )
