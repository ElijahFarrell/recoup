"""The HTTP API: thin and stateless. Every write appends to the inbox or event log and returns.

Nothing here runs the agent. Workers do, after claiming the case.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field
from sqlalchemy import select

from .approvals import ApprovalAlreadyDecided, approval_to_dict, decide
from .config import get_settings
from .constants import ApprovalStatus, Decision, EventKind, InputKind, InputSource
from .db import Database
from .events import append_event, load_events_after
from .inbox import enqueue_input
from .models import Approval, Case
from .timers import fire_due_timers

# Milestone (WorkOS AuthKit): replace with the signed-in user from the session.
DEV_USER_ID = "dev-user"


class CreateCaseRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    details: str = Field(default="", description="What happened, in the user's words. Becomes the case's first input.")
    agent_type: str = "medical_bill"
    source: InputSource = InputSource.API


class CaseInputRequest(BaseModel):
    text: str = Field(min_length=1)
    source: InputSource = InputSource.API


class DecisionRequest(BaseModel):
    decision: Decision
    message: str | None = Field(default=None, description="For a rejection: what to change. The agent sees it.")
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
        "created_at": case.created_at.isoformat() + "Z",
        "updated_at": case.updated_at.isoformat() + "Z",
    }


def create_app(database: Database | None = None) -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Chase API")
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
            case = Case(owner_id=DEV_USER_ID, title=body.title, agent_type=body.agent_type)
            session.add(case)
            session.flush()
            append_event(session, case.id, EventKind.CASE_CREATED, {"title": case.title, "agent_type": case.agent_type})
            if body.details.strip():
                enqueue_input(session, case.id, InputKind.MESSAGE, {"text": body.details}, source=body.source)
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
            load_case(session, case_id)
            item = enqueue_input(session, case_id, InputKind.MESSAGE, {"text": body.text}, source=body.source)
            return {"inbox_id": item.id}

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
        `follow=false` returns the backlog and closes (handy for tests and scripts).
        """
        with database.transaction() as session:
            load_case(session, case_id)
        cursor = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
        while True:
            for event in await asyncio.to_thread(load_events_after, database, case_id, cursor):
                cursor = event["seq"]
                yield ServerSentEvent(id=str(event["seq"]), event=event["kind"], data=event)
            if not follow or await request.is_disconnected():
                return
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

    @app.post("/internal/tick")
    def tick(database: DatabaseDependency) -> dict[str, int]:
        """What a production cron calls. Locally the worker loop does this itself."""
        return {"timers_fired": fire_due_timers(database)}

    return app
