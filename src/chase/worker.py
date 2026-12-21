"""The worker loop: fire timers, relay the outbox, then claim a case and run its inputs.

Run as many workers as you like (`chase worker`, several terminals). Any worker can run
any case; the lease makes sure only one runs a given case at a time.
"""

import logging
import secrets
import time
import traceback
from dataclasses import dataclass, field

from .config import Settings, get_settings
from .constants import EventKind
from .db import Database
from .email import EmailConnector
from .events import append_event
from .inbox import mark_input_done, mark_input_failed, next_pending_input
from .leases import Claim, LeaseKeeper, LeaseLost, claim_next_case, release
from .outbox import deliver_pending
from .runner import run_input
from .timers import fire_due_timers

logger = logging.getLogger("chase.worker")


@dataclass
class Worker:
    database: Database
    graph: object
    connector: EmailConnector
    settings: Settings = field(default_factory=get_settings)
    worker_id: str = field(default_factory=lambda: f"worker_{secrets.token_hex(3)}")
    run_scheduler: bool = True

    def run_once(self) -> bool:
        """One pass. Returns True if it did any work."""
        did_work = False
        if self.run_scheduler:
            did_work |= fire_due_timers(self.database) > 0
            did_work |= deliver_pending(self.database, self.connector) > 0

        with self.database.transaction() as session:
            claim = claim_next_case(session, self.worker_id, self.settings.lease_seconds)
        if claim is None:
            return did_work

        keeper = LeaseKeeper(
            self.database, claim,
            lease_seconds=self.settings.lease_seconds, heartbeat_seconds=self.settings.heartbeat_seconds,
        )
        try:
            with keeper:
                self._run_pending_inputs(claim, keeper)
        except LeaseLost:
            # Another worker owns the case now. Don't mark anything failed: the input isn't
            # bad, we just aren't allowed to touch it. The new owner retries it.
            logger.warning("%s lost its lease on %s; stopping", self.worker_id, claim.case_id)
        finally:
            with self.database.transaction() as session:
                release(session, claim)
        return True

    def _run_pending_inputs(self, claim: Claim, keeper: LeaseKeeper) -> None:
        """Run the case's inputs one at a time, oldest first, until none are left.

        `keeper` heartbeats the lease in the background. LeaseLost propagates to run_once.
        """
        while True:
            keeper.raise_if_lost()
            with self.database.transaction() as session:
                item = next_pending_input(session, claim.case_id)
            if item is None:
                return
            try:
                run_input(self.graph, self.database, claim, item, check_lease=keeper.raise_if_lost)
            except LeaseLost:
                raise
            except Exception as error:
                logger.exception("run failed for case %s input %s", claim.case_id, item.id)
                with self.database.transaction() as session:
                    mark_input_failed(session, item.id, "".join(traceback.format_exception_only(error)), claim)
                    append_event(session, claim.case_id, EventKind.RUN_FAILED, {"inbox_id": item.id, "error": str(error)[:500]})
                return  # leave the rest for a later claim
            with self.database.transaction() as session:
                mark_input_done(session, item.id, claim)

    def run_until_idle(self, max_passes: int = 50) -> None:
        """For tests and scripts: keep going until a pass finds nothing to do."""
        for _ in range(max_passes):
            if not self.run_once():
                return
        raise RuntimeError(f"worker still busy after {max_passes} passes")

    def run_forever(self) -> None:
        logger.info("%s started", self.worker_id)
        while True:
            if not self.run_once():
                time.sleep(self.settings.idle_poll_seconds)
