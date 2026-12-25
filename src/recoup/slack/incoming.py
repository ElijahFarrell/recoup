"""What people write and press in Slack, turned into the same inputs the web app makes.

A direct message opens a case, and a reply in its thread goes to that case. Slack sends an event
again when we take longer than three seconds, so each is marked in the transaction that acts on it.
"""

import json
import logging
import re
from collections.abc import Callable
from datetime import timedelta
from html import unescape
from textwrap import shorten
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..approvals import ApprovalAlreadyDecided, decide
from ..cases import open_case
from ..constants import CaseType, Decision, InputSource, SlackAction, StepOutcome
from ..db import Database, insert_once, utc_now
from ..files import MAX_FILES_PER_MESSAGE, FileRejected, attach_files, store_file
from ..inbox import DailyLimitReached, check_daily_cases
from ..messages import is_go_ahead, receive_message
from ..models import Approval, Case, SlackDelivery, SlackLink, SlackThread
from ..people import cases_seen_by, personal_workspace_id
from ..steps import StepAlreadyFinished, UnknownStep, finish_step
from .client import Message, SlackApp, SlackError, SlackUnavailable
from .links import find_link, forget_team

logger = logging.getLogger("recoup.slack")

# Slack retries for about an hour.
DELIVERIES_KEPT_FOR = timedelta(days=1)
# With a file, and with a reply that's also shown outside its thread. The other subtypes are
# edits, deletions and notices.
MESSAGE_SUBTYPES = {None, "file_share", "thread_broadcast"}
MAX_TITLE_CHARS = 120

DAILY_LIMIT_TEXT = "That's the limit for one day. Try again tomorrow."
NO_SUCH_CASE_TEXT = "I can't find the case this thread was about. Send a new message to start another."
WHICH_ONE_TEXT = "I'm not sure which one you mean. Use the buttons, or reply in that case's thread."
FILE_PROBLEM_TEXT = "I couldn't get that file from Slack. Try sending it again."

Work = Callable[[Session], None]


def handle_event(database: Database, slack: SlackApp, web_url: str, delivery: dict[str, Any]) -> None:
    event, team_id = delivery.get("event", {}), delivery.get("team_id", "")
    if event.get("type") == "app_uninstalled":
        with database.transaction() as session:
            forget_team(session, team_id)
    elif event.get("type") == "message" and event.get("user") and not event.get("bot_id") and event.get("subtype") in MESSAGE_SUBTYPES:
        _receive(database, slack, web_url, delivery["event_id"], team_id, event)


def handle_action(database: Database, slack: SlackApp, payload: dict[str, Any]) -> None:
    """Someone pressed a button. The card changes once a worker sees the answer in the event log."""
    action = (payload.get("actions") or [{}])[0]
    if action.get("action_id") not in ANSWERS:
        return  # a link: Slack opened it
    answered = json.loads(action["value"])
    with database.transaction() as session:
        link = find_link(session, payload["user"]["team_id"], payload["user"]["id"])
        case = _find_case(session, link, Case.id == answered["case_id"]) if link else None
        if case is None:
            return
        try:
            with session.begin_nested():
                _answer(session, case, answered["ask_id"], SlackAction(action["action_id"]), author_id=link.user_id)
            return
        except (ApprovalAlreadyDecided, StepAlreadyFinished, UnknownStep):
            return  # answered somewhere else first, and the card is about to say so
        except DailyLimitReached:
            thread = session.get(SlackThread, case.id)
    _say(slack, link, DAILY_LIMIT_TEXT, thread.thread_ts if thread else None)


ANSWERS = {
    SlackAction.APPROVE: Decision.APPROVE,
    SlackAction.REJECT: Decision.REJECT,
    SlackAction.STEP_DONE: StepOutcome.DONE,
    SlackAction.STEP_STUCK: StepOutcome.STUCK,
}


def _answer(session: Session, case: Case, ask_id: str, action: SlackAction, *, author_id: str) -> None:
    answer = ANSWERS[action]
    if isinstance(answer, StepOutcome):
        finish_step(session, case_id=case.id, step_id=ask_id, outcome=answer, note=None, source=InputSource.SLACK, author_id=author_id)
        return
    approval = session.get(Approval, ask_id)
    if approval is not None and approval.case_id == case.id:
        decide(session, ask_id, answer, via=InputSource.SLACK, by=author_id)


def _receive(database: Database, slack: SlackApp, web_url: str, event_id: str, team_id: str, event: dict[str, Any]) -> None:
    with database.transaction() as session:
        if session.get(SlackDelivery, event_id):
            return
        link = find_link(session, team_id, event["user"])
        # Someone else in a workspace that has the app. Any of its tokens can answer them.
        colleague = None if link else session.scalars(select(SlackLink).where(SlackLink.team_id == team_id)).first()
    thread_ts = event.get("thread_ts") or event["ts"]
    if link is None:
        if colleague and _handle_once(database, event_id, lambda session: None):
            _say(slack, colleague, f"Connect your own account first, and I'll get to work: {web_url}/settings/general", thread_ts, channel_id=event["channel"])
        return

    try:
        files = _download_files(slack, link, event.get("files", []))
        is_new = _handle_once(database, event_id, lambda session: _pass_on(session, link, event, files))
    except (FileRejected, WhichCase) as problem:
        answer = str(problem)
    except SlackUnavailable:
        logger.warning("couldn't download a file", exc_info=True)
        answer = FILE_PROBLEM_TEXT
    except DailyLimitReached:
        answer = DAILY_LIMIT_TEXT
    else:
        if is_new:
            _show_seen(slack, link, event["ts"])
        return
    if _handle_once(database, event_id, lambda session: None):
        _say(slack, link, answer, thread_ts)


class WhichCase(Exception):
    """The message is for the user: it isn't clear which case they mean."""


def _pass_on(session: Session, link: SlackLink, event: dict[str, Any], files: list[tuple[str, bytes]]) -> None:
    """A reply goes to its thread's case. Anything else opens a new one."""
    text = plain_text(event.get("text", ""))
    is_reply = event.get("thread_ts") not in (None, event["ts"])
    case = _find_case(session, link, Case.id.in_(select(SlackThread.case_id).where(SlackThread.thread_ts == event["thread_ts"]))) if is_reply else None
    if is_reply and case is None:
        raise WhichCase(NO_SUCH_CASE_TEXT)
    if not is_reply and not files and is_go_ahead(text):
        raise WhichCase(WHICH_ONE_TEXT)
    if not text.strip() and not files:
        return

    file_ids = [store_file(session, owner_id=link.user_id, name=name, content=content).id for name, content in files]
    if case:
        receive_message(session, case, text, file_ids=file_ids, source=InputSource.SLACK, author_id=link.user_id)
        return
    check_daily_cases(session, link.user_id)
    first_line = text.strip().split("\n")[0] or files[0][0]
    case = open_case(
        session, workspace_id=personal_workspace_id(link.user_id), owner_id=link.user_id,
        title=shorten(first_line, MAX_TITLE_CHARS, placeholder="…"), case_type=CaseType.UNSORTED, source=InputSource.SLACK,
        first_message={"text": text, "files": attach_files(session, link.user_id, file_ids)}, author_id=link.user_id,
    )
    session.add(SlackThread(case_id=case.id, thread_ts=event["ts"]))


def _handle_once(database: Database, event_id: str, work: Work) -> bool:
    """Do the work and mark the event, both or neither. False if it was handled before."""
    with database.transaction() as session:
        session.execute(delete(SlackDelivery).where(SlackDelivery.received_at < utc_now() - DELIVERIES_KEPT_FOR))
        _, is_new = insert_once(session, SlackDelivery(event_id=event_id), SlackDelivery.event_id == event_id)
        if is_new:
            work(session)
        return is_new


def _find_case(session: Session, link: SlackLink, *conditions: Any) -> Case | None:
    return session.scalars(cases_seen_by(link.user_id).where(*conditions)).first()


def _download_files(slack: SlackApp, link: SlackLink, files: list[dict[str, Any]]) -> list[tuple[str, bytes]]:
    if len(files) > MAX_FILES_PER_MESSAGE:
        raise FileRejected(f"I can take {MAX_FILES_PER_MESSAGE} files in one message. Send the rest in another.")
    return [(file.get("name") or "file", slack.download(link.sealed_token, file)) for file in files]


def _say(slack: SlackApp, link: SlackLink, text: str, thread_ts: str | None, *, channel_id: str | None = None) -> None:
    try:
        slack.post(link.sealed_token, channel_id or link.channel_id, Message(text), thread_ts=thread_ts)
    except SlackError:
        logger.warning("couldn't answer in Slack", exc_info=True)


def _show_seen(slack: SlackApp, link: SlackLink, ts: str) -> None:
    try:
        slack.show_seen(link.sealed_token, link.channel_id, ts)
    except SlackError:
        logger.info("couldn't add the reaction", exc_info=True)  # only a nicety


def plain_text(text: str) -> str:
    """Undo Slack's own markup: <https://a.com|a.com> and <mailto:x@y.com|x@y.com> become what the user typed."""
    without_links = re.sub(r"<(?:mailto:|tel:)?([^<>|]+)(?:\|([^<>]*))?>", lambda link: link[2] or link[1], text)
    return unescape(without_links)
