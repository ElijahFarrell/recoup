"""The reply an agent is writing right now, so interfaces can show it word by word.

This is deliberately not in the event log. The log is the durable record: replaying it must
give each message once, complete. Half-written text is only worth showing while it's being
written, so there is one row per case, overwritten as the text grows and deleted in the same
transaction that logs the finished message.

It goes through the database because the worker writes the text and the API streams it, and
they are separate processes.
"""

import time
from typing import Any

from langchain_core.messages import AIMessageChunk, BaseMessage
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .agent import AGENT_NAME
from .constants import LiveEventKind
from .db import Database
from .leases import Claim, assert_lease_held
from .models import LiveReply

# Tokens arrive far faster than anyone reads. Writing at this pace keeps the database quiet.
WRITE_INTERVAL_SECONDS = 0.1


class LiveReplyWriter:
    """Collects one run's tokens and saves the text so far, at most every WRITE_INTERVAL_SECONDS."""

    def __init__(self, database: Database, claim: Claim) -> None:
        self.database = database
        self.claim = claim
        self.message_id: str | None = None
        self.text = ""
        self.last_written_at = 0.0

    def add(self, message: BaseMessage, metadata: dict[str, Any]) -> None:
        # Subagents stream too, but their words are for the case agent, not the user.
        if not isinstance(message, AIMessageChunk) or metadata.get("lc_agent_name") != AGENT_NAME:
            return
        new_text = str(message.text)
        if not new_text:
            return
        if message.id != self.message_id:
            self.message_id = message.id
            self.text = ""
        self.text += new_text
        if time.monotonic() - self.last_written_at < WRITE_INTERVAL_SECONDS:
            return
        with self.database.transaction() as session:
            assert_lease_held(session, self.claim)
            session.merge(LiveReply(case_id=self.claim.case_id, message_id=self.message_id, text=self.text))
        self.last_written_at = time.monotonic()


def clear_live_reply(session: Session, case_id: str) -> None:
    session.execute(delete(LiveReply).where(LiveReply.case_id == case_id))


def load_live_reply(database: Database, case_id: str) -> dict[str, Any] | None:
    """The reply in progress as an SSE payload, or None. It has no `seq`: it isn't in the log."""
    with database.transaction() as session:
        live_reply = session.get(LiveReply, case_id)
        if live_reply is None:
            return None
        return live_reply_event(case_id, live_reply.message_id, live_reply.text)


def live_reply_event(case_id: str, message_id: str | None, text: str) -> dict[str, Any]:
    return {"case_id": case_id, "kind": LiveEventKind.AGENT_TYPING, "payload": {"message_id": message_id, "text": text}}
