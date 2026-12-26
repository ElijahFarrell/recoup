"""Plays a scenario against the real system: real worker, inbox, approvals, outbox and model.

Only five things are fake: outgoing email, the mailbox, the websites, web searches, and the clock. Each run gets its own
throwaway database, so runs can go in parallel and never touch your cases.
"""

import re
import tempfile
from contextvars import ContextVar
from datetime import datetime, timedelta
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select

import recoup.db
from recoup.agent import build_agent
from recoup.approvals import decide
from recoup.config import get_settings
from recoup.connectors import Connectors
from recoup.constants import DEV_USER_ID, ApprovalStatus, ConnectorName, Decision, InputKind, InputSource, OutboxStatus, StepOutcome
from recoup.db import Database, utc_now
from recoup.email import FakeEmailConnector
from recoup.email.mailbox import EmailAttachment, MailboxEmail, SearchResult
from recoup.events import load_events_after
from recoup.inbox import enqueue_input
from recoup.memory import facts_of
from recoup.messages import receive_message
from recoup.models import Approval, Case, ConnectedEmail, OutboxMessage, RememberedFact
from recoup.orchestrator import Orchestrator
from recoup.people import personal_workspace_id
from recoup.steps import finish_step, open_steps
from recoup.testing import FakeBrowser, FakeWebSearch, add_dev_user
from recoup.worker import Worker

from .scenario import SCENARIO_START, Approve, DaysPass, EmailArrives, Reject, Scenario, Step, UserSays, UserSignsIn
from .transcript import Draft, SavedFact, Transcript, Turn

CASE_TITLE = "New case"

# ---------- the clock ----------

# How far this run's clock is from the real one. A context variable, because runs share a process.
_clock_offset: ContextVar[timedelta] = ContextVar("clock_offset", default=timedelta(0))


class _SimulatedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.now(tz) + _clock_offset.get()


def install_simulated_clock() -> None:
    """Every timestamp in Recoup comes from recoup.db.utc_now, so shifting this one name shifts them all."""
    recoup.db.datetime = _SimulatedDatetime


# ---------- the mailbox ----------


class SimulatedMailbox:
    """A few emails, found by shared words. Remembers what the agent saw, as a source of facts."""

    def __init__(self, emails: list[MailboxEmail], attachment_texts: dict[str, str]) -> None:
        self.emails = emails
        self.attachment_texts = attachment_texts
        self.text_shown: list[str] = []

    def search(self, owner_id: str, query: str, limit: int) -> SearchResult:
        words = {word for word in re.findall(r"[a-z]{3,}", re.sub(r"\b\w+_than:\S+", "", query.lower()))} - {"from", "subject", "and"}
        found = [email for email in self.emails if words & set(re.findall(r"[a-z]{3,}", _searchable(email).lower()))]
        return SearchResult(self._show(found[:limit]))

    def read_thread(self, owner_id: str, thread_id: str, address: str | None = None) -> list[MailboxEmail]:
        return self._show([email for email in self.emails if email.thread_id == thread_id])

    def download(self, owner_id: str, attachment: EmailAttachment) -> bytes:
        text = self.attachment_texts[attachment.name]
        self.text_shown.append(text)
        return text.encode()

    def _show(self, emails: list[MailboxEmail]) -> list[MailboxEmail]:
        self.text_shown.extend(f"{email.received_at}\n{_searchable(email)}" for email in emails)
        return emails


def _searchable(email: MailboxEmail) -> str:
    return f"{email.sender}\n{email.subject}\n{email.text}"


# ---------- the run ----------


def simulate(
    scenario: Scenario, model: str | BaseChatModel, orchestrator: Orchestrator | None = None, callbacks: list | None = None
) -> Transcript:
    install_simulated_clock()
    _clock_offset.set(SCENARIO_START - datetime.now(recoup.db.UTC).replace(tzinfo=None))
    mailbox = SimulatedMailbox(scenario.mailbox, scenario.attachment_texts) if scenario.mailbox is not None else None
    browser = FakeBrowser(scenario.websites) if scenario.websites is not None else None
    web_search = FakeWebSearch(scenario.web_answer) if scenario.web_answer is not None else None
    with tempfile.TemporaryDirectory() as folder:
        database = Database(f"sqlite:///{Path(folder) / 'eval.db'}")
        database.create_tables()
        add_dev_user(database)
        # Every tool is there, as in production. Outlook, Drive and Calendar are never connected, so none of their calls happen.
        graph = build_agent(
            model=model, checkpointer=InMemorySaver(), mailbox=mailbox, connectors=Connectors(client=None), browser=browser,
            web_search=web_search,
        ).with_config(callbacks=callbacks or [])
        worker = Worker(
            database=database, graph=graph, connector=FakeEmailConnector(), orchestrator=orchestrator, settings=get_settings(),
            find_connected=lambda owner_id: frozenset({ConnectorName.GMAIL} if mailbox else ()),
        )
        with database.transaction() as session:
            case = Case(workspace_id=personal_workspace_id(DEV_USER_ID), owner_id=DEV_USER_ID, title=CASE_TITLE)
            session.add(case)
            session.flush()
            case_id = case.id
            # The mailbox that comes first in the scenario is the user's default.
            for address in dict.fromkeys(email.mailbox for email in scenario.mailbox or [] if email.mailbox):
                session.add(ConnectedEmail(account_id=address, owner_id=DEV_USER_ID, connector=ConnectorName.GMAIL, address=address))
                session.flush()
            for fact in scenario.remembers:
                ended_at = utc_now() - timedelta(days=fact.ended_days_ago) if fact.ended_days_ago else None
                session.add(RememberedFact(
                    workspace_id=case.workspace_id, text=fact.text, can_change=fact.can_change,
                    confirmed_at=utc_now() - timedelta(days=fact.confirmed_days_ago), ended_at=ended_at,
                ))

        turns: list[Turn] = []
        broken_step = None
        last_seq = 0
        for step in scenario.steps:
            broken_step = _take_step(database, case_id, step, browser)
            if broken_step:
                break
            happened_at = utc_now()
            worker.run_until_idle()
            events = load_events_after(database, case_id, last_seq)
            last_seq = events[-1]["seq"] if events else last_seq
            turns.append(Turn(_describe(step), happened_at, events))

        with database.transaction() as session:
            case = session.get_one(Case, case_id)
            sent_rows = session.scalars(select(OutboxMessage).where(OutboxMessage.status == OutboxStatus.SENT).order_by(OutboxMessage.id))
            sent = [Draft(-1, row.to_address, row.subject, row.body) for row in sent_rows]
            transcript = Transcript(
                turns=turns,
                sources="\n".join([_describe(step) for step in scenario.steps] + [fact.text for fact in scenario.remembers] + (mailbox.text_shown if mailbox else []) + (browser.text_shown if browser else []) + ([scenario.web_answer] if web_search and web_search.questions else [])),
                web_answer=scenario.web_answer or "",
                sent=sent,
                final_status=case.status,
                final_summary=case.summary,
                broken_step=broken_step,
                memory=[
                    SavedFact(fact.text, is_confirmed=fact.confirmed_at is not None, has_ended=fact.ended_at is not None)
                    for fact in facts_of(session, case.workspace_id)
                ],
            )
        database.engine.dispose()
        return transcript


def _take_step(database: Database, case_id: str, step: Step, browser: FakeBrowser | None) -> str | None:
    """Make the step happen. Returns why it couldn't, or None."""
    if isinstance(step, DaysPass):
        _clock_offset.set(_clock_offset.get() + timedelta(days=step.days))
        return None
    with database.transaction() as session:
        if isinstance(step, UserSays):
            receive_message(session, session.get_one(Case, case_id), step.text, file_ids=[], source=InputSource.WEB, author_id=DEV_USER_ID)
        elif isinstance(step, EmailArrives):
            payload = {"from_address": step.from_address, "subject": step.subject, "body": step.body}
            enqueue_input(session, case_id, InputKind.EMAIL_RECEIVED, payload, source=InputSource.EMAIL)
        elif isinstance(step, UserSignsIn):
            handed_over = next((open_step for open_step in open_steps(session, case_id) if open_step.payload.get("in_browser")), None)
            if handed_over is None:
                return "the browser wasn't handed over to sign in"
            browser.current = browser.pages[step.url]
            step_id = handed_over.payload["step_id"]
            finish_step(session, case_id=case_id, step_id=step_id, outcome=StepOutcome.DONE, note=None, source=InputSource.WEB, author_id=DEV_USER_ID)
        else:
            approval = session.scalars(
                select(Approval).where(Approval.status == ApprovalStatus.PENDING).order_by(Approval.created_at.desc())
            ).first()
            if approval is None:
                return f"there was nothing to {type(step).__name__.lower()}"
            decision = Decision.APPROVE if isinstance(step, Approve) else Decision.REJECT
            decide(session, approval.id, decision, via=InputSource.WEB, by=DEV_USER_ID, message=step.note if isinstance(step, Reject) else None)
    return None


def _describe(step: Step) -> str:
    match step:
        case UserSays(text):
            return f"USER SAYS: {text}"
        case EmailArrives(from_address, subject, body):
            return f"EMAIL ARRIVES\nFrom: {from_address}\nSubject: {subject}\n{body}"
        case Approve():
            return "USER APPROVES what the agent asked for, and it happens."
        case Reject(note):
            return f"USER REJECTS THE DRAFT, with this note: {note}" if note else "USER REJECTS THE DRAFT, without a note."
        case UserSignsIn(url):
            return f"USER SIGNS IN on the page they were handed, and lands on {url}"
        case DaysPass(days):
            return f"{days} DAYS PASS."
