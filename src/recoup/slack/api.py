"""Connecting Slack in Settings, and the two addresses Slack itself calls."""

import json
import logging
from typing import Annotated, Any
from urllib.parse import parse_qs

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response

from ..db import Database
from ..login_api import CurrentUserId
from ..models import SlackLink
from .client import Message, SlackApp, SlackError
from .incoming import handle_action, handle_event
from .links import connect, disconnect

logger = logging.getLogger("recoup.slack")

WELCOME_TEXT = (
    "You're connected. Tell me about a charge you want back, and attach the bill if you have it. "
    "Each case gets its own thread, and nothing is sent until you say so."
)


def add_slack(app: FastAPI, database: Database, slack: SlackApp | None, web_url: str) -> None:
    """Without `slack` (no Slack keys), the settings page hides it."""

    def require_slack() -> SlackApp:
        if slack is None:
            raise HTTPException(503, "Slack isn't set up on this server")
        return slack

    SlackDependency = Annotated[SlackApp, Depends(require_slack)]

    @app.get("/slack")
    def slack_status(user_id: CurrentUserId) -> dict[str, bool]:
        with database.transaction() as session:
            return {"available": slack is not None, "connected": slack is not None and session.get(SlackLink, user_id) is not None}

    @app.post("/slack/connect")
    def start_connecting(user_id: CurrentUserId, slack: SlackDependency) -> dict[str, str]:
        return {"sign_in_url": slack.connect_url(user_id)}

    @app.get("/slack/callback")
    def finish_connecting(user_id: CurrentUserId, slack: SlackDependency, code: str = "", state: str = "") -> Response:
        """Slack sends people back here, also when they said no. Settings shows which it was."""
        if code:
            try:
                installation = slack.finish_connecting(user_id, code=code, state=state)
                with database.transaction() as session:
                    link = connect(session, slack, user_id, installation)
                slack.post(link.sealed_token, link.channel_id, Message(WELCOME_TEXT))
            except SlackError:
                logger.warning("connecting Slack failed", exc_info=True)
        return RedirectResponse(f"{web_url}/settings/general", status_code=302)

    @app.delete("/slack", status_code=204)
    def disconnect_slack(user_id: CurrentUserId, slack: SlackDependency) -> None:
        disconnect(database, slack, user_id)

    # Slack calls the next two. Nobody is signed in there: the signature says it's Slack, and the
    # person's id in Slack says whose account it is.

    async def signed_body(request: Request, slack: SlackDependency) -> bytes:
        body = await request.body()
        if not slack.is_from_slack(body, request.headers):
            raise HTTPException(403, "that signature isn't Slack's")
        return body

    @app.post("/slack/events")
    async def receive_event(request: Request) -> dict[str, Any]:
        try:
            delivery = json.loads(await request.body())
        except ValueError as error:
            raise HTTPException(400, "not JSON") from error
        if isinstance(delivery, dict) and delivery.get("type") == "url_verification":
            # Slack asks this once, while the app is being made and its keys aren't here yet.
            return {"challenge": str(delivery.get("challenge", ""))[:200]}
        await signed_body(request, require_slack())
        await run_in_threadpool(handle_event, database, slack, web_url, delivery)
        return {}

    @app.post("/slack/actions")
    async def receive_action(body: Annotated[bytes, Depends(signed_body)]) -> Response:
        payload = json.loads(parse_qs(body.decode())["payload"][0])
        await run_in_threadpool(handle_action, database, slack, payload)
        return Response()
