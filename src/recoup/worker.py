"""The worker: fires timers, relays the outbox, claims cases and runs their inputs.

One process runs several cases at once, each on its own thread. A run is mostly waiting
for the model, so threads are enough. Run as many processes as you like too (`recoup
worker`, several terminals): any thread can run any case, and the lease makes sure only
one runs a given case at a time.
"""

import logging
import secrets
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import exists, select

from .config import Settings, get_settings
from .constants import ConnectorName, EventKind, Feature, InboxStatus, OutboxStatus
from .connectors import ConnectorError
from .db import Database
from .deletion import finish_deletions, is_due
from .email import EmailConnector
from .events import append_event
from .inbox import mark_input_done, mark_input_failed, next_pending_input, pause_input, resume_paused_inputs
from .leases import Claim, LeaseKeeper, LeaseLost, claim_next_case, has_paused_input, release
from .live_reply import clear_live_reply
from .models import Case, InboxItem, OutboxMessage
from .orchestrator import Orchestrator
from .outbox import deliver_pending
from .runner import run_input
from .slack import SlackApp, deliver_to_slack, tell_about_feedback
from .sorting import sort_new_case
from .spending import LimitReached, SpendingLimits, SpendingMeter
from .timers import fire_due_timers

logger = logging.getLogger("recoup.worker")


@dataclass
class Worker:
    database: Database
    graph: object
    connector: EmailConnector
    # Sorts new cases into types. Without one, every new case gets the general playbook.
    orchestrator: Orchestrator | None = None
    # Which accounts an owner has connected. By default, whatever the agent was built with.
    find_connected: Callable[[str], frozenset[ConnectorName]] = lambda owner_id: frozenset(ConnectorName)
    # What's switched on for a person. By default, everything.
    find_features: Callable[[str], frozenset[Feature]] = lambda user_id: frozenset(Feature)
    # Deletes a person at the other services we use: connected accounts, browser, login.
    erase_elsewhere: Callable[[str], None] = lambda user_id: None
    # Without it, cases are only told about in the web app.
    slack: SlackApp | None = None
    # Without any, spending is only recorded.
    spending_limits: SpendingLimits | None = None
    settings: Settings = field(default_factory=get_settings)
    worker_id: str = field(default_factory=lambda: f"worker_{secrets.token_hex(3)}")
    run_scheduler: bool = True

    def run_once(self) -> bool:
        """One pass, on the calling thread. Returns True if it did any work."""
        scheduler_worked = self.run_scheduler and self.run_scheduler_once()
        return self.run_next_case() or scheduler_worked

    def run_scheduler_once(self) -> bool:
        """Fire due timers, send queued emails, tell Slack what's new and finish deletions. Returns True if there were any."""
        resume_paused_inputs(self.database, self.spending_limits)
        timers_fired = fire_due_timers(self.database)
        emails_sent = deliver_pending(self.database, self.connector)
        slack_messages_sent = deliver_to_slack(self.database, self.slack, self.settings.web_url)
        slack_messages_sent += tell_about_feedback(self.database, self.slack, self.settings.feedback_reader_email, self.settings.web_url)
        deletions_finished = finish_deletions(self.database, self.graph.checkpointer, self.erase_elsewhere)
        return timers_fired + emails_sent + slack_messages_sent + deletions_finished > 0

    def run_next_case(self) -> bool:
        """Claim one case and run its pending inputs. Returns False if no case was waiting."""
        with self.database.transaction() as session:
            claim = claim_next_case(session, self.worker_id, self.settings.lease_seconds)
        if claim is None:
            return False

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
        with self.database.transaction() as session:
            owner_id = session.get_one(Case, claim.case_id).owner_id
        while True:
            keeper.raise_if_lost()
            with self.database.transaction() as session:
                item = next_pending_input(session, claim.case_id)
            if item is None:
                return
            meter = SpendingMeter(self.database, self.spending_limits, user_id=owner_id, case_id=claim.case_id)
            try:
                item = sort_new_case(self.database, claim, item, self.orchestrator, meter)
                run_input(
                    self.graph, self.database, claim, item, meter,
                    check_lease=keeper.raise_if_lost, connected=self._connected_accounts(owner_id),
                    features=self.find_features(owner_id),
                )
            except LeaseLost:
                raise
            except LimitReached as reached:
                with self.database.transaction() as session:
                    pause_input(session, item.id, reached, claim)
                    clear_live_reply(session, claim.case_id)
                return
            except Exception as error:
                logger.exception("run failed for case %s input %s", claim.case_id, item.id)
                with self.database.transaction() as session:
                    mark_input_failed(session, item.id, "".join(traceback.format_exception_only(error)), claim)
                    clear_live_reply(session, claim.case_id)
                    append_event(session, claim.case_id, EventKind.RUN_FAILED, {"inbox_id": item.id, "error": str(error)[:500]})
                return  # leave the rest for a later claim
            with self.database.transaction() as session:
                mark_input_done(session, item.id, claim)

    def _connected_accounts(self, owner_id: str) -> frozenset[ConnectorName]:
        try:
            return self.find_connected(owner_id)
        except ConnectorError:
            logger.warning("couldn't look up connected accounts for %s; running without them", owner_id, exc_info=True)
            return frozenset()

    def run_until_done(self, max_seconds: float) -> None:
        """For serverless: work until nothing is pending, then return. Never past `max_seconds`
        for new work; a run cut off by the platform is resumed by whoever claims its case next.

        "Pending" includes inputs another worker is on or that wait out a retry, so a crash
        elsewhere is picked up here. Not a case a spending limit paused: that can take weeks.
        """
        stop_at = time.monotonic() + max_seconds
        while time.monotonic() < stop_at:
            if self.run_once():
                continue
            if not self._has_pending_work():
                return
            time.sleep(self.settings.idle_poll_seconds)

    def _has_pending_work(self) -> bool:
        with self.database.transaction() as session:
            return bool(
                session.scalar(select(exists().where(InboxItem.status == InboxStatus.PENDING, ~has_paused_input(InboxItem.case_id))))
                or session.scalar(select(exists().where(OutboxMessage.status == OutboxStatus.PENDING)))
                or session.scalar(select(exists().where(is_due())))
            )

    def run_until_idle(self, max_passes: int = 50) -> None:
        """For tests and scripts: keep going until a pass finds nothing to do."""
        for _ in range(max_passes):
            if not self.run_once():
                return
        raise RuntimeError(f"worker still busy after {max_passes} passes")

    def run_forever(self, concurrency: int) -> None:
        """Run up to `concurrency` cases at once, plus the scheduler on a thread of its own
        so a long run never delays an approved email."""
        loops = [self.run_next_case] * concurrency
        if self.run_scheduler:
            loops.append(self.run_scheduler_once)
        threads = [threading.Thread(target=self._repeat, args=(loop,), daemon=True) for loop in loops]
        for thread in threads:
            thread.start()
        logger.info("%s started, up to %d cases at once", self.worker_id, concurrency)
        for thread in threads:
            thread.join()

    def _repeat(self, do_work: Callable[[], bool]) -> None:
        while True:
            try:
                did_work = do_work()
            except Exception:
                # A thread that died here would quietly shrink the worker, so log and retry.
                logger.exception("%s: %s failed", self.worker_id, do_work.__name__)
                did_work = False
            if not did_work:
                time.sleep(self.settings.idle_poll_seconds)
