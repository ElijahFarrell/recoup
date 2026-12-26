"""The HTTP API: thin and stateless. Every write appends to the inbox or event log and returns.

Nothing here runs the case agent. Workers do, after claiming the case. The one model call the
API makes itself is the email scan the user asks for, because they're waiting for its answer.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import asdict
from math import ceil
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field, SecretStr, model_validator
from sqlalchemy import select

from .approvals import ApprovalAlreadyDecided, NotAnOption, approval_to_dict, decide
from .browser import BrowserError, KernelBrowser, NoPageOpen
from .config import get_settings
from .connectors import ConnectorError
from .cases import amount_at_stake, open_case, set_case_mode
from .constants import (
    LIMIT_REACHED_TEXT,
    AgentMode,
    ApprovalStatus,
    CaseType,
    ConnectFrom,
    ConnectorName,
    Decision,
    EventKind,
    FindingDecision,
    InputKind,
    InputSource,
    Rating,
    StepOutcome,
)
from .db import Database
from .deletion import delete_case
from .email.mailbox import Accounts
from .email_accounts import MAX_ACCOUNTS, accounts_of, set_default
from .email_replies import collect_replies
from .email_scan import FindingAlreadyDecided, decide_finding, new_findings, scan_mailbox
from .events import load_events_after
from .feedback import (
    MAX_NOTE_CHARS,
    FeedbackFields,
    NothingToRate,
    all_reports,
    feedback_on,
    feedback_to_dict,
    give_feedback,
    load_report,
    take_back,
)
from .files import (
    MAX_FILE_BYTES,
    MAX_FILES_PER_MESSAGE,
    FileRejected,
    UnknownFile,
    attach_files,
    discard_file,
    file_to_dict,
    load_file,
    store_file,
)
from .inbox import DailyLimitReached, check_daily_cases, enqueue_input
from .live_reply import live_reply_event, load_live_reply
from .login import Login
from .login_api import CurrentUserId, add_login
from .login_form import Credentials
from .memory import MAX_FACT_CHARS, FactRefused, add_fact, confirm_fact, edit_fact, fact_to_dict, facts_of
from .messages import receive_message
from .models import Approval, Case, Finding, RememberedFact
from .orchestrator import Orchestrator
from .people import cases_seen_by, personal_workspace_id, reads_reports
from .playbooks import MAX_PLAYBOOK_CHARS, playbooks_of, reset_playbook, save_playbook
from .sign_in import sign_in
from .slack import SlackApp
from .slack.api import add_slack
from .spending import MICROS_PER_DOLLAR, LimitReached, SpendingLimits, is_unlimited, spent_this_month, start_of_next_month
from .steps import StepAlreadyFinished, UnknownStep, finish_step, open_steps


# Room for a long email thread pasted in.
MAX_MESSAGE_CHARS = 50_000

# For a password or a code. Longer than any site takes.
MAX_CREDENTIAL_CHARS = 1_000

# Every case type but "unsorted", which has no playbook.
PlaybookType = Literal[CaseType.MEDICAL_BILL, CaseType.SUBSCRIPTION, CaseType.GENERAL]


class CreateCaseRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    details: str = Field(default="", max_length=MAX_MESSAGE_CHARS, description="What happened, in the user's words. Becomes the case's first input.")
    file_ids: list[str] = Field(default=[], max_length=MAX_FILES_PER_MESSAGE, description="Uploads to include with the details.")
    agent_type: CaseType = Field(default=CaseType.UNSORTED, description="Unsorted: the orchestrator picks a type.")
    mode: AgentMode = Field(default=AgentMode.AUTO, description="What the agent may do without asking.")
    source: InputSource = InputSource.API


class CaseInputRequest(BaseModel):
    text: str = Field(default="", max_length=MAX_MESSAGE_CHARS)
    file_ids: list[str] = Field(default=[], max_length=MAX_FILES_PER_MESSAGE)
    source: InputSource = InputSource.API

    @model_validator(mode="after")
    def says_something(self) -> "CaseInputRequest":
        if not self.text.strip() and not self.file_ids:
            raise ValueError("write something or attach a file")
        return self


class ModeRequest(BaseModel):
    mode: AgentMode
    source: InputSource = InputSource.API


class DecisionRequest(BaseModel):
    decision: Decision
    message: str | None = Field(default=None, description="For a rejection: what to change. The agent sees it.")
    from_address: str | None = Field(default=None, description="For an email: the user's mailbox to send it from, if not the one it was shown with.")
    source: InputSource = InputSource.API


class FinishStepRequest(BaseModel):
    outcome: StepOutcome
    note: str | None = Field(default=None, description="What happened, in the user's words. The agent sees it.")
    source: InputSource = InputSource.API


class DefaultAccountRequest(BaseModel):
    address: str


class SignInRequest(BaseModel):
    """What the user typed on a sign-in card. No limits here: a validation error would quote it."""

    username: SecretStr = SecretStr("")
    password: SecretStr = SecretStr("")
    code: SecretStr = SecretStr("")
    source: InputSource = InputSource.API


class DecideFindingRequest(BaseModel):
    decision: FindingDecision
    source: InputSource = InputSource.API


class SavePlaybookRequest(BaseModel):
    instructions: str = Field(min_length=1, max_length=MAX_PLAYBOOK_CHARS, description="Markdown. Replaces the whole text.")


class FactRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_FACT_CHARS)
    can_change: bool = Field(description="Whether it may stop being true one day, like an insurer or an address.")


class FeedbackRequest(BaseModel):
    rating: Rating
    note: str = Field(default="", max_length=MAX_NOTE_CHARS)
    share_case: bool = Field(default=False, description="Keep a copy of the case up to this message for whoever runs Recoup.")


class InboundEmailRequest(BaseModel):
    """Simulated inbound email. The Composio Gmail trigger will post the real thing."""

    case_id: str
    from_address: str
    subject: str = ""
    body: str
    message_id: str | None = None


def case_to_dict(case: Case) -> dict[str, Any]:
    return {
        "id": case.id,
        "title": case.title,
        "agent_type": case.agent_type,
        "status": case.status,
        "summary": case.summary,
        "amount_at_stake": amount_at_stake(case),
        "mode": case.mode,
        "created_at": case.created_at.isoformat() + "Z",
        "updated_at": case.updated_at.isoformat() + "Z",
    }


def finding_to_dict(finding: Finding) -> dict[str, Any]:
    return {
        "id": finding.id,
        "merchant": finding.merchant,
        "title": finding.title,
        "reason": finding.reason,
        "case_type": finding.case_type,
        "status": finding.status,
        "case_id": finding.case_id,
        "received_at": finding.received_at,
    }


def create_app(
    database: Database | None = None, accounts: Accounts | None = None, orchestrator: Orchestrator | None = None,
    browser: KernelBrowser | None = None, login: Login | None = None, limits: SpendingLimits | None = None,
    slack: SlackApp | None = None,
) -> FastAPI:
    """Without `accounts` (no Composio key) there is nothing to connect or scan, and without `browser`
    (no Kernel key) nothing to look at. The API says so. Without `login`, everyone is the dev user, and without `limits` nobody runs out."""
    settings = get_settings()
    app = FastAPI(title="Recoup API")
    app.state.database = database or Database(settings.database_url)
    add_login(app, app.state.database, login, settings.web_url, settings.feedback_reader_email)
    add_slack(app, app.state.database, slack, settings.web_url)

    def get_database(request: Request) -> Database:
        return request.app.state.database

    DatabaseDependency = Annotated[Database, Depends(get_database)]

    def load_case(session, user_id: str, case_id: str) -> Case:
        case = session.scalars(cases_seen_by(user_id).where(Case.id == case_id)).first()
        if case is None:
            raise HTTPException(404, f"no case {case_id}")
        return case

    def visible_case_id(user_id: CurrentUserId, case_id: str, database: DatabaseDependency) -> str:
        """For a route that streams: once it has started answering, it's too late for a 404."""
        with database.transaction() as session:
            return load_case(session, user_id, case_id).id

    @app.exception_handler(DailyLimitReached)
    def daily_limit_reached(_request: Request, _error: DailyLimitReached) -> JSONResponse:
        return JSONResponse({"detail": "That's the limit for one day. Try again tomorrow."}, status_code=429)

    @app.exception_handler(LimitReached)
    def limit_reached(_request: Request, error: LimitReached) -> JSONResponse:
        return JSONResponse({"detail": LIMIT_REACHED_TEXT[error.limit]}, status_code=429)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/cases", status_code=201)
    def create_case(user_id: CurrentUserId, body: CreateCaseRequest, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            check_daily_cases(session, user_id)
            has_message = body.details.strip() or body.file_ids
            first_message = {"text": body.details, "files": attach_files(session, user_id, body.file_ids)} if has_message else None
            case = open_case(
                session, workspace_id=personal_workspace_id(user_id), owner_id=user_id, title=body.title,
                case_type=body.agent_type, source=body.source, first_message=first_message, mode=body.mode, author_id=user_id,
            )
            return case_to_dict(case)

    @app.get("/cases")
    def list_cases(user_id: CurrentUserId, database: DatabaseDependency) -> list[dict[str, Any]]:
        with database.transaction() as session:
            cases = session.scalars(
                cases_seen_by(user_id).order_by(Case.updated_at.desc())
            ).all()
            return [case_to_dict(case) for case in cases]

    @app.get("/cases/{case_id}")
    def get_case(user_id: CurrentUserId, case_id: str, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            return case_to_dict(load_case(session, user_id, case_id))

    @app.delete("/cases/{case_id}", status_code=204)
    def remove_case(user_id: CurrentUserId, case_id: str, database: DatabaseDependency) -> None:
        with database.transaction() as session:
            delete_case(session, load_case(session, user_id, case_id), requested_by=user_id)

    @app.post("/cases/{case_id}/inputs", status_code=202)
    def add_input(user_id: CurrentUserId, case_id: str, body: CaseInputRequest, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            item = receive_message(session, load_case(session, user_id, case_id), body.text, file_ids=body.file_ids, source=body.source, author_id=user_id)
            return {"inbox_id": item.id if item else None}

    @app.put("/cases/{case_id}/mode")
    def change_mode(user_id: CurrentUserId, case_id: str, body: ModeRequest, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            case = load_case(session, user_id, case_id)
            set_case_mode(session, case, body.mode, body.source)
            session.flush()
            return case_to_dict(case)

    # ---------- attached files ----------

    @app.exception_handler(FileRejected)
    def file_rejected(_request: Request, error: FileRejected) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=415)

    @app.exception_handler(UnknownFile)
    def unknown_file(_request: Request, error: UnknownFile) -> JSONResponse:
        return JSONResponse({"detail": f"no file {error}"}, status_code=404)

    @app.post("/files", status_code=201)
    async def upload_file(user_id: CurrentUserId, request: Request, name: str, database: DatabaseDependency) -> dict[str, Any]:
        """The body is the file itself. Send its id with a message to attach it."""
        content = bytearray()
        async for chunk in request.stream():
            content += chunk
            if len(content) > MAX_FILE_BYTES:
                break  # store_file says why; no need to read the rest

        def store() -> dict[str, Any]:
            with database.transaction() as session:
                return file_to_dict(store_file(session, owner_id=user_id, name=name, content=bytes(content)))

        return await asyncio.to_thread(store)

    @app.get("/files/{file_id}")
    def get_file(user_id: CurrentUserId, file_id: str, database: DatabaseDependency) -> Response:
        with database.transaction() as session:
            file = load_file(session, user_id, file_id)
            return Response(
                file.content, media_type=file.media_type,
                headers={
                    "Content-Disposition": f"inline; filename*=UTF-8''{quote(file.name)}",
                    "X-Content-Type-Options": "nosniff",
                    "Cache-Control": "private, max-age=86400, immutable",
                },
            )

    @app.delete("/files/{file_id}", status_code=204)
    def delete_file(user_id: CurrentUserId, file_id: str, database: DatabaseDependency) -> None:
        """Only removes a file that hasn't been sent."""
        with database.transaction() as session:
            discard_file(session, user_id, file_id)

    @app.get("/cases/{case_id}/approvals")
    def list_approvals(user_id: CurrentUserId, case_id: str, database: DatabaseDependency, status: ApprovalStatus | None = ApprovalStatus.PENDING) -> list[dict[str, Any]]:
        with database.transaction() as session:
            load_case(session, user_id, case_id)
            query = select(Approval).where(Approval.case_id == case_id).order_by(Approval.created_at)
            if status:
                query = query.where(Approval.status == status)
            return [approval_to_dict(approval) for approval in session.scalars(query)]

    @app.post("/approvals/{approval_id}", status_code=202)
    def decide_approval(user_id: CurrentUserId, approval_id: str, body: DecisionRequest, database: DatabaseDependency) -> dict[str, Any]:
        try:
            with database.transaction() as session:
                approval = session.get(Approval, approval_id)
                if approval is None:
                    raise HTTPException(404, f"no approval {approval_id}")
                load_case(session, user_id, approval.case_id)
                approval = decide(session, approval_id, body.decision, via=body.source, by=user_id, message=body.message, from_address=body.from_address)
                return approval_to_dict(approval)
        except ApprovalAlreadyDecided as error:
            raise HTTPException(409, str(error)) from error
        except NotAnOption as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/cases/{case_id}/events", response_class=EventSourceResponse)
    async def stream_events(
        case_id: Annotated[str, Depends(visible_case_id)],
        request: Request,
        database: DatabaseDependency,
        last_event_id: Annotated[str | None, Header()] = None,
        after: int = 0,
        follow: bool = True,
    ) -> AsyncIterator[ServerSentEvent]:
        """Replay the case's events after `Last-Event-ID` (or `?after=`), then keep streaming.

        Browsers' EventSource sends Last-Event-ID automatically when they reconnect.
        While the agent writes a reply, `agent.typing` events carry its text so far. They have
        no id because they aren't in the log, so reconnecting never replays them.

        `follow=false` returns the backlog and closes (handy for tests and scripts).
        """
        cursor = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
        shown_reply = None
        if follow:
            # A proxy may hold back the response until its first byte, and a quiet case has none to send.
            yield ServerSentEvent(comment="open")
        while True:
            # Read the live reply before the log. If the finished message lands in between, we
            # see it in the log and drop the older partial text instead of sending it after.
            live_reply = await asyncio.to_thread(load_live_reply, database, case_id) if follow else None
            new_events = await asyncio.to_thread(load_events_after, database, case_id, cursor)
            for event in new_events:
                cursor = event["seq"]
                yield ServerSentEvent(id=str(event["seq"]), event=event["kind"], data=event)
            if not follow or await request.is_disconnected():
                return
            just_finished = any(event["kind"] == EventKind.AGENT_MESSAGE for event in new_events)
            if live_reply != shown_reply and not just_finished:
                typing = live_reply or live_reply_event(case_id, None, "")  # empty text: nothing being written
                yield ServerSentEvent(event=typing["kind"], data=typing)
                shown_reply = live_reply
            await asyncio.sleep(settings.event_poll_seconds)

    if login is None:
        @app.post("/webhooks/email", status_code=202)
        def inbound_email(user_id: CurrentUserId, body: InboundEmailRequest, database: DatabaseDependency) -> dict[str, Any]:
            """Pretend an email arrived. It believes whatever it's told, so it only exists on your own
            machine. The real thing would use Gmail's own signed notifications."""
            with database.transaction() as session:
                load_case(session, user_id, body.case_id)
                item = enqueue_input(
                    session,
                    body.case_id,
                    InputKind.EMAIL_RECEIVED,
                    body.model_dump(exclude={"case_id"}),
                    source=InputSource.EMAIL,
                )
                return {"inbox_id": item.id}

    # ---------- guided steps ----------

    @app.post("/cases/{case_id}/steps/{step_id}", status_code=202)
    def answer_step(user_id: CurrentUserId, case_id: str, step_id: str, body: FinishStepRequest, database: DatabaseDependency) -> dict[str, Any]:
        try:
            with database.transaction() as session:
                load_case(session, user_id, case_id)
                finish_step(session, case_id=case_id, step_id=step_id, outcome=body.outcome, note=body.note, source=body.source, author_id=user_id)
        except UnknownStep as error:
            raise HTTPException(404, f"no step {step_id}") from error
        except StepAlreadyFinished as error:
            raise HTTPException(409, "this step was already answered") from error
        return {"step_id": step_id, "outcome": body.outcome}

    # ---------- feedback ----------

    @app.get("/cases/{case_id}/feedback")
    def list_feedback(user_id: CurrentUserId, case_id: str, database: DatabaseDependency) -> list[dict[str, Any]]:
        with database.transaction() as session:
            return [feedback_to_dict(feedback) for feedback in feedback_on(session, load_case(session, user_id, case_id).id, user_id)]

    @app.put("/cases/{case_id}/feedback/{event_seq}")
    def rate_message(user_id: CurrentUserId, case_id: str, event_seq: int, body: FeedbackRequest, database: DatabaseDependency) -> dict[str, Any]:
        try:
            with database.transaction() as session:
                fields = FeedbackFields(rating=body.rating, note=body.note, share_case=body.share_case)
                return feedback_to_dict(give_feedback(session, load_case(session, user_id, case_id), user_id, event_seq, fields))
        except NothingToRate as error:
            raise HTTPException(404, f"no message {event_seq} from the agent") from error

    @app.delete("/cases/{case_id}/feedback/{event_seq}", status_code=204)
    def remove_rating(user_id: CurrentUserId, case_id: str, event_seq: int, database: DatabaseDependency) -> None:
        with database.transaction() as session:
            take_back(session, load_case(session, user_id, case_id), user_id, event_seq)

    def check_reads_reports(user_id: CurrentUserId, database: DatabaseDependency) -> None:
        with database.transaction() as session:
            if not reads_reports(session, user_id, settings.feedback_reader_email):
                raise HTTPException(404, "no such page")

    @app.get("/reports", dependencies=[Depends(check_reads_reports)])
    def list_reports(database: DatabaseDependency) -> list[dict[str, Any]]:
        """Everyone's feedback, for the one person who runs Recoup."""
        with database.transaction() as session:
            return all_reports(session)

    @app.get("/reports/{report_id}", dependencies=[Depends(check_reads_reports)])
    def get_report(report_id: str, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            report = load_report(session, report_id)
            if report is None:
                raise HTTPException(404, f"no report {report_id}")
            return report

    # ---------- the agent's browser ----------

    def need_browser() -> KernelBrowser:
        if browser is None:
            raise HTTPException(503, "KERNEL_API_KEY is not set, so the agent has no browser")
        return browser

    BrowserDependency = Annotated[KernelBrowser, Depends(need_browser)]

    @app.exception_handler(BrowserError)
    def browser_failed(_request: Request, error: BrowserError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404 if isinstance(error, NoPageOpen) else 502)

    @app.get("/browser")
    def get_browser(user_id: CurrentUserId) -> dict[str, bool]:
        return {"available": browser is not None, "has_logins": browser is not None and browser.has_logins(user_id)}

    @app.post("/cases/{case_id}/browser/view")
    def view_browser(
        user_id: CurrentUserId, case_id: str, database: DatabaseDependency, browser: BrowserDependency, step_id: str | None = None
    ) -> dict[str, str]:
        """An address where the user can watch and use the case's browser. With `step_id`, a browser that
        closed while the user was away opens again at the page that step is about."""
        with database.transaction() as session:
            owner_id = load_case(session, user_id, case_id).owner_id
            step = next((step for step in open_steps(session, case_id) if step.payload["step_id"] == step_id), None)
            page_url = step.payload["url"] if step else None
        try:
            return {"live_view_url": browser.live_view_url(owner_id, case_id)}
        except NoPageOpen:
            if not page_url:
                raise
        browser.open(owner_id, case_id, page_url)
        return {"live_view_url": browser.live_view_url(owner_id, case_id)}

    @app.post("/cases/{case_id}/steps/{step_id}/sign-in")
    def sign_in_for_step(
        user_id: CurrentUserId, case_id: str, step_id: str, body: SignInRequest, database: DatabaseDependency, browser: BrowserDependency
    ) -> dict[str, str]:
        """Type the user's password or code into the page, once. It isn't stored, and the agent never sees it."""
        typed = Credentials(*(secret.get_secret_value() for secret in (body.username, body.password, body.code)))
        if max(len(typed.username), len(typed.password), len(typed.code)) > MAX_CREDENTIAL_CHARS:
            raise HTTPException(422, "that's too long")
        with database.transaction() as session:
            owner_id = load_case(session, user_id, case_id).owner_id
        try:
            status = sign_in(
                database, browser, case_id=case_id, owner_id=owner_id, step_id=step_id, credentials=typed, source=body.source, author_id=user_id
            )
        except UnknownStep as error:
            raise HTTPException(404, f"no sign-in {step_id}") from error
        except StepAlreadyFinished as error:
            raise HTTPException(409, "this step was already answered") from error
        return {"status": status}

    @app.delete("/browser/logins", status_code=204)
    def forget_browser_logins(user_id: CurrentUserId, browser: BrowserDependency) -> None:
        browser.forget_logins(user_id)

    # ---------- the free allowance ----------

    @app.get("/allowance")
    def get_allowance(user_id: CurrentUserId, database: DatabaseDependency) -> dict[str, Any]:
        """How much of this month's allowance is used. `used_percent` is null for someone without a limit."""
        with database.transaction() as session:
            if limits is None or is_unlimited(session, user_id, limits):
                used_percent = None
            else:
                used_percent = min(100, ceil(spent_this_month(session, user_id) / (limits.person_monthly_dollars * MICROS_PER_DOLLAR) * 100))
        return {"used_percent": used_percent, "renews_at": start_of_next_month().isoformat() + "Z"}

    # ---------- connected accounts ----------

    def need_accounts() -> Accounts:
        if accounts is None:
            raise HTTPException(503, "COMPOSIO_API_KEY is not set, so there are no accounts to connect")
        return accounts

    AccountsDependency = Annotated[Accounts, Depends(need_accounts)]

    @app.exception_handler(ConnectorError)
    def connector_failed(_request: Request, error: ConnectorError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=502)

    @app.get("/connectors")
    def list_connectors(user_id: CurrentUserId, database: DatabaseDependency) -> dict[str, Any]:
        """`addresses` are the email accounts of that kind, the default one first."""
        connected = accounts.connectors.connected(user_id) if accounts else frozenset()
        with database.transaction() as session:
            return {
                "available": accounts is not None,
                "connectors": [
                    {"name": name, "connected": name in connected, "addresses": [account.address for account in accounts_of(session, user_id, name)]}
                    for name in ConnectorName
                ],
            }

    @app.post("/connectors/{name}/connect")
    def connect_account(
        user_id: CurrentUserId, name: ConnectorName, accounts: AccountsDependency, database: DatabaseDependency,
        case_id: str | None = None, connect_from: ConnectFrom = ConnectFrom.SETTINGS,
    ) -> dict[str, str]:
        """Where to sign in. Afterwards the user lands back on the case that asked, or on the page they came from."""
        page = "" if connect_from == ConnectFrom.HOME else "settings/connectors"
        with database.transaction() as session:
            if len(accounts_of(session, user_id, name)) >= MAX_ACCOUNTS:
                raise HTTPException(409, f"You can connect up to {MAX_ACCOUNTS} accounts per app. Disconnect one first.")
            if case_id:
                page = f"cases/{load_case(session, user_id, case_id).id}"
        return {"sign_in_url": accounts.connectors.sign_in_link(user_id, name, return_to=f"{settings.web_url}/{page}")}

    @app.delete("/connectors/{name}", status_code=204)
    def disconnect_account(user_id: CurrentUserId, name: ConnectorName, accounts: AccountsDependency, address: str | None = None) -> None:
        """With `address`, only that email account."""
        accounts.connectors.disconnect(user_id, name, address)

    @app.put("/connectors/{name}/default", status_code=204)
    def send_from_account(user_id: CurrentUserId, name: ConnectorName, body: DefaultAccountRequest, database: DatabaseDependency) -> None:
        """The email account new emails go out from, unless the case points to another one."""
        with database.transaction() as session:
            if body.address not in {account.address for account in accounts_of(session, user_id, name)}:
                raise HTTPException(404, f"no account {body.address}")
            set_default(session, user_id, name, body.address)

    @app.post("/replies/check")
    def check_replies(user_id: CurrentUserId, accounts: AccountsDependency, database: DatabaseDependency) -> dict[str, int]:
        """Look for answers to the emails Recoup sent for this user. Cheap to call often: it skips what it just looked at."""
        return {"new_replies": collect_replies(database, accounts.mailbox, user_id)}

    # ---------- playbooks ----------

    @app.get("/playbooks")
    def list_playbooks(user_id: CurrentUserId, database: DatabaseDependency) -> list[dict[str, Any]]:
        with database.transaction() as session:
            return [asdict(playbook) for playbook in playbooks_of(session, personal_workspace_id(user_id))]

    @app.put("/playbooks/{case_type}")
    def edit_playbook(user_id: CurrentUserId, case_type: PlaybookType, body: SavePlaybookRequest, database: DatabaseDependency) -> dict[str, Any]:
        """For cases that start from now on. Ones already running keep the text they started with."""
        with database.transaction() as session:
            return asdict(save_playbook(session, personal_workspace_id(user_id), case_type, body.instructions))

    @app.delete("/playbooks/{case_type}")
    def use_default_playbook(user_id: CurrentUserId, case_type: PlaybookType, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            return asdict(reset_playbook(session, personal_workspace_id(user_id), case_type))

    # ---------- what Recoup remembers ----------

    @app.exception_handler(FactRefused)
    def fact_refused(_request: Request, error: FactRefused) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    def load_fact(session, user_id: str, fact_id: str) -> RememberedFact:
        fact = session.get(RememberedFact, fact_id, with_for_update=True)
        if fact is None or fact.workspace_id != personal_workspace_id(user_id):
            raise HTTPException(404, f"no fact {fact_id}")
        return fact

    @app.get("/memory")
    def list_facts(user_id: CurrentUserId, database: DatabaseDependency) -> list[dict[str, Any]]:
        with database.transaction() as session:
            return [fact_to_dict(fact) for fact in facts_of(session, personal_workspace_id(user_id))]

    @app.post("/memory", status_code=201)
    def create_fact(user_id: CurrentUserId, body: FactRequest, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            fact = add_fact(session, personal_workspace_id(user_id), body.text, body.can_change)
            session.flush()
            return fact_to_dict(fact)

    @app.put("/memory/{fact_id}")
    def change_fact(user_id: CurrentUserId, fact_id: str, body: FactRequest, database: DatabaseDependency) -> dict[str, Any]:
        """New words make a new fact, and the old one is kept with an end date."""
        with database.transaction() as session:
            fact = edit_fact(session, load_fact(session, user_id, fact_id), body.text, body.can_change)
            session.flush()
            return fact_to_dict(fact)

    @app.post("/memory/{fact_id}/confirm")
    def say_fact_is_true(user_id: CurrentUserId, fact_id: str, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            fact = load_fact(session, user_id, fact_id)
            confirm_fact(session, fact)
            return fact_to_dict(fact)

    @app.delete("/memory/{fact_id}", status_code=204)
    def forget_fact(user_id: CurrentUserId, fact_id: str, database: DatabaseDependency) -> None:
        with database.transaction() as session:
            session.delete(load_fact(session, user_id, fact_id))

    # ---------- what the email scan found ----------

    @app.get("/findings")
    def list_findings(user_id: CurrentUserId, database: DatabaseDependency) -> list[dict[str, Any]]:
        with database.transaction() as session:
            return [finding_to_dict(finding) for finding in new_findings(session, user_id)]

    @app.post("/findings/scan")
    def scan_now(user_id: CurrentUserId, database: DatabaseDependency, accounts: AccountsDependency) -> dict[str, int]:
        if orchestrator is None:
            raise HTTPException(503, "no model is configured for the scan")
        return {"new_findings": scan_mailbox(database, accounts.mailbox, orchestrator, user_id, limits)}

    @app.post("/findings/{finding_id}")
    def answer_finding(user_id: CurrentUserId, finding_id: str, body: DecideFindingRequest, database: DatabaseDependency) -> dict[str, Any]:
        try:
            with database.transaction() as session:
                finding = session.get(Finding, finding_id, with_for_update=True)
                if finding is None or finding.owner_id != user_id:
                    raise HTTPException(404, f"no finding {finding_id}")
                return finding_to_dict(decide_finding(session, finding, body.decision, source=body.source, author_id=user_id))
        except FindingAlreadyDecided as error:
            raise HTTPException(409, str(error)) from error

    return app
