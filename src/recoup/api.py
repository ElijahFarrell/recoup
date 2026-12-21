"""The HTTP API: thin and stateless. Every write appends to the inbox or event log and returns.

Nothing here runs the case agent. Workers do, after claiming the case. The one model call the
API makes itself is the email scan the user asks for, because they're waiting for its answer.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from .approvals import ApprovalAlreadyDecided, approval_to_dict, decide
from .browser import BrowserError, KernelBrowser, NoPageOpen
from .config import get_settings
from .connectors import ConnectorError
from .cases import open_case, set_case_mode
from .constants import (
    DEV_USER_ID,
    AgentMode,
    ApprovalStatus,
    CaseType,
    ConnectorName,
    Decision,
    EventKind,
    FindingDecision,
    InputKind,
    InputSource,
    StepOutcome,
)
from .db import Database
from .email.mailbox import Accounts
from .email_scan import FindingAlreadyDecided, decide_finding, new_findings, scan_mailbox
from .events import load_events_after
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
from .inbox import enqueue_input
from .live_reply import live_reply_event, load_live_reply
from .messages import receive_message
from .models import Approval, Case, Finding
from .orchestrator import Orchestrator
from .steps import StepAlreadyFinished, UnknownStep, finish_step, open_steps


class CreateCaseRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    details: str = Field(default="", description="What happened, in the user's words. Becomes the case's first input.")
    file_ids: list[str] = Field(default=[], max_length=MAX_FILES_PER_MESSAGE, description="Uploads to include with the details.")
    agent_type: CaseType = Field(default=CaseType.UNSORTED, description="Unsorted: the orchestrator picks a type.")
    mode: AgentMode = Field(default=AgentMode.AUTO, description="What the agent may do without asking.")
    source: InputSource = InputSource.API


class CaseInputRequest(BaseModel):
    text: str = ""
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
    source: InputSource = InputSource.API


class FinishStepRequest(BaseModel):
    outcome: StepOutcome
    note: str | None = Field(default=None, description="What happened, in the user's words. The agent sees it.")
    source: InputSource = InputSource.API


class DecideFindingRequest(BaseModel):
    decision: FindingDecision
    source: InputSource = InputSource.API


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
    browser: KernelBrowser | None = None,
) -> FastAPI:
    """Without `accounts` (no Composio key) there is nothing to connect or scan, and without `browser`
    (no Kernel key) nothing to look at. The API says so."""
    settings = get_settings()
    app = FastAPI(title="ReCoup API")
    app.state.database = database or Database(settings.database_url)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_database(request: Request) -> Database:
        return request.app.state.database

    DatabaseDependency = Annotated[Database, Depends(get_database)]

    def load_case(session, case_id: str) -> Case:
        case = session.get(Case, case_id)
        if case is None or case.owner_id != DEV_USER_ID:
            raise HTTPException(404, f"no case {case_id}")
        return case

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/cases", status_code=201)
    def create_case(body: CreateCaseRequest, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            has_message = body.details.strip() or body.file_ids
            first_message = {"text": body.details, "files": attach_files(session, DEV_USER_ID, body.file_ids)} if has_message else None
            case = open_case(
                session, owner_id=DEV_USER_ID, title=body.title, case_type=body.agent_type, source=body.source,
                first_message=first_message, mode=body.mode,
            )
            return case_to_dict(case)

    @app.get("/cases")
    def list_cases(database: DatabaseDependency) -> list[dict[str, Any]]:
        with database.transaction() as session:
            cases = session.scalars(
                select(Case).where(Case.owner_id == DEV_USER_ID).order_by(Case.updated_at.desc())
            ).all()
            return [case_to_dict(case) for case in cases]

    @app.get("/cases/{case_id}")
    def get_case(case_id: str, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            return case_to_dict(load_case(session, case_id))

    @app.post("/cases/{case_id}/inputs", status_code=202)
    def add_input(case_id: str, body: CaseInputRequest, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            item = receive_message(session, load_case(session, case_id), body.text, file_ids=body.file_ids, source=body.source)
            return {"inbox_id": item.id if item else None}

    @app.put("/cases/{case_id}/mode")
    def change_mode(case_id: str, body: ModeRequest, database: DatabaseDependency) -> dict[str, Any]:
        with database.transaction() as session:
            case = load_case(session, case_id)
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
    async def upload_file(request: Request, name: str, database: DatabaseDependency) -> dict[str, Any]:
        """The body is the file itself. Send its id with a message to attach it."""
        content = bytearray()
        async for chunk in request.stream():
            content += chunk
            if len(content) > MAX_FILE_BYTES:
                break  # store_file says why; no need to read the rest

        def store() -> dict[str, Any]:
            with database.transaction() as session:
                return file_to_dict(store_file(session, owner_id=DEV_USER_ID, name=name, content=bytes(content)))

        return await asyncio.to_thread(store)

    @app.get("/files/{file_id}")
    def get_file(file_id: str, database: DatabaseDependency) -> Response:
        with database.transaction() as session:
            file = load_file(session, DEV_USER_ID, file_id)
            return Response(
                file.content, media_type=file.media_type,
                headers={
                    "Content-Disposition": f"inline; filename*=UTF-8''{quote(file.name)}",
                    "X-Content-Type-Options": "nosniff",
                    "Cache-Control": "private, max-age=86400, immutable",
                },
            )

    @app.delete("/files/{file_id}", status_code=204)
    def delete_file(file_id: str, database: DatabaseDependency) -> None:
        """Only removes a file that hasn't been sent."""
        with database.transaction() as session:
            discard_file(session, DEV_USER_ID, file_id)

    @app.get("/cases/{case_id}/approvals")
    def list_approvals(case_id: str, database: DatabaseDependency, status: ApprovalStatus | None = ApprovalStatus.PENDING) -> list[dict[str, Any]]:
        with database.transaction() as session:
            load_case(session, case_id)
            query = select(Approval).where(Approval.case_id == case_id).order_by(Approval.created_at)
            if status:
                query = query.where(Approval.status == status)
            return [approval_to_dict(approval) for approval in session.scalars(query)]

    @app.post("/approvals/{approval_id}", status_code=202)
    def decide_approval(approval_id: str, body: DecisionRequest, database: DatabaseDependency) -> dict[str, Any]:
        try:
            with database.transaction() as session:
                approval = session.get(Approval, approval_id)
                if approval is None:
                    raise HTTPException(404, f"no approval {approval_id}")
                load_case(session, approval.case_id)
                approval = decide(session, approval_id, body.decision, via=body.source, message=body.message)
                return approval_to_dict(approval)
        except ApprovalAlreadyDecided as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/cases/{case_id}/events", response_class=EventSourceResponse)
    async def stream_events(
        case_id: str,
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
        with database.transaction() as session:
            load_case(session, case_id)
        cursor = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
        shown_reply = None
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

    @app.post("/webhooks/email", status_code=202)
    def inbound_email(body: InboundEmailRequest, database: DatabaseDependency) -> dict[str, Any]:
        """Milestone (Composio): verify the webhook signature, dedupe on message_id, and map
        the Gmail thread to its case instead of trusting a case_id in the body."""
        with database.transaction() as session:
            load_case(session, body.case_id)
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
    def answer_step(case_id: str, step_id: str, body: FinishStepRequest, database: DatabaseDependency) -> dict[str, Any]:
        try:
            with database.transaction() as session:
                load_case(session, case_id)
                finish_step(session, case_id=case_id, step_id=step_id, outcome=body.outcome, note=body.note, source=body.source)
        except UnknownStep as error:
            raise HTTPException(404, f"no step {step_id}") from error
        except StepAlreadyFinished as error:
            raise HTTPException(409, "this step was already answered") from error
        return {"step_id": step_id, "outcome": body.outcome}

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
    def get_browser() -> dict[str, bool]:
        return {"available": browser is not None, "has_logins": browser is not None and browser.has_logins(DEV_USER_ID)}

    @app.post("/cases/{case_id}/browser/view")
    def view_browser(
        case_id: str, database: DatabaseDependency, browser: BrowserDependency, step_id: str | None = None
    ) -> dict[str, str]:
        """An address where the user can watch and use the case's browser. With `step_id`, a browser that
        closed while the user was away opens again at the page that step is about."""
        with database.transaction() as session:
            owner_id = load_case(session, case_id).owner_id
            step = next((step for step in open_steps(session, case_id) if step.payload["step_id"] == step_id), None)
            page_url = step.payload["url"] if step else None
        try:
            return {"live_view_url": browser.live_view_url(owner_id, case_id)}
        except NoPageOpen:
            if not page_url:
                raise
        browser.open(owner_id, case_id, page_url)
        return {"live_view_url": browser.live_view_url(owner_id, case_id)}

    @app.delete("/browser/logins", status_code=204)
    def forget_browser_logins(browser: BrowserDependency) -> None:
        browser.forget_logins(DEV_USER_ID)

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
    def list_connectors() -> dict[str, Any]:
        connected = accounts.connectors.connected(DEV_USER_ID) if accounts else frozenset()
        return {
            "available": accounts is not None,
            "connectors": [{"name": name, "connected": name in connected} for name in ConnectorName],
        }

    @app.post("/connectors/{name}/connect")
    def connect_account(
        name: ConnectorName, accounts: AccountsDependency, database: DatabaseDependency, case_id: str | None = None
    ) -> dict[str, str]:
        """Where to sign in. Afterwards the user lands back on the case that asked, or on the connectors page."""
        page = "connectors"
        if case_id:
            with database.transaction() as session:
                page = f"cases/{load_case(session, case_id).id}"
        return {"sign_in_url": accounts.connectors.sign_in_link(DEV_USER_ID, name, return_to=f"{settings.web_url}/{page}")}

    @app.delete("/connectors/{name}", status_code=204)
    def disconnect_account(name: ConnectorName, accounts: AccountsDependency) -> None:
        accounts.connectors.disconnect(DEV_USER_ID, name)

    # ---------- what the email scan found ----------

    @app.get("/findings")
    def list_findings(database: DatabaseDependency) -> list[dict[str, Any]]:
        with database.transaction() as session:
            return [finding_to_dict(finding) for finding in new_findings(session, DEV_USER_ID)]

    @app.post("/findings/scan")
    def scan_now(database: DatabaseDependency, accounts: AccountsDependency) -> dict[str, int]:
        if orchestrator is None:
            raise HTTPException(503, "no model is configured for the scan")
        return {"new_findings": scan_mailbox(database, accounts.mailbox, orchestrator, DEV_USER_ID)}

    @app.post("/findings/{finding_id}")
    def answer_finding(finding_id: str, body: DecideFindingRequest, database: DatabaseDependency) -> dict[str, Any]:
        try:
            with database.transaction() as session:
                finding = session.get(Finding, finding_id, with_for_update=True)
                if finding is None or finding.owner_id != DEV_USER_ID:
                    raise HTTPException(404, f"no finding {finding_id}")
                return finding_to_dict(decide_finding(session, finding, body.decision, source=body.source))
        except FindingAlreadyDecided as error:
            raise HTTPException(409, str(error)) from error

    return app
