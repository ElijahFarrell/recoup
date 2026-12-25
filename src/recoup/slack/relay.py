"""Sends what's new on each case to its Slack thread.

`posted_seq` says up to which event a case has been looked at, and it moves only after Slack took
the message. So if a worker dies in between, a message can come twice, but never not at all: a
missed question would leave a case waiting for someone who doesn't know. Emails do the opposite
(outbox.py), because a stranger would get those twice.
"""

import logging

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from ..db import Database, insert_once
from ..models import Case, Event, SlackLink, SlackThread
from .client import SlackApp, SlackError, SlackRemoved, SlackUnavailable
from .links import forget
from .messages import CaseLog, answered_ask, asks_in, message_about

logger = logging.getLogger("recoup.slack")


def deliver_to_slack(database: Database, slack: SlackApp | None, web_url: str) -> int:
    """Returns how many messages were posted or changed."""
    if slack is None:
        return 0
    with database.transaction() as session:
        linked_cases = select(Case.id).join(SlackLink, SlackLink.user_id == Case.owner_id)
        for case_id in session.scalars(linked_cases.where(~exists().where(SlackThread.case_id == Case.id))).all():
            insert_once(session, SlackThread(case_id=case_id), SlackThread.case_id == case_id)
        has_news = exists().where(Event.case_id == SlackThread.case_id, Event.seq > SlackThread.posted_seq)
        case_ids = session.scalars(select(SlackThread.case_id).where(has_news, SlackThread.case_id.in_(linked_cases))).all()
    return sum(_catch_up(database, slack, web_url, case_id) for case_id in case_ids)


def _catch_up(database: Database, slack: SlackApp, web_url: str, case_id: str) -> int:
    with database.transaction() as session:
        # Another worker may be on it. Holding the row while we post keeps the messages in order.
        thread = session.scalars(select(SlackThread).where(SlackThread.case_id == case_id).with_for_update(skip_locked=True)).first()
        if thread is None:
            return 0
        case = session.get_one(Case, case_id)
        link = session.get(SlackLink, case.owner_id)
        if link is None:
            return 0
        events = session.scalars(select(Event).where(Event.case_id == case_id).order_by(Event.seq)).all()
        log = CaseLog(case, list(events), web_url)
        sent_count = 0
        for event in [event for event in events if event.seq > thread.posted_seq]:
            try:
                sent_count += _tell(slack, link, thread, event, log)
            except SlackRemoved:
                logger.info("Slack was disconnected from the other side for %s", link.user_id)
                forget(session, link)
                return sent_count
            except SlackUnavailable:
                logger.warning("Slack didn't answer; the rest of %s waits for the next pass", case_id, exc_info=True)
                return sent_count
            except SlackError:
                logger.exception("Slack refused the message about event %s of %s; going on without it", event.seq, case_id)
            thread.posted_seq = event.seq
        return sent_count


def _tell(slack: SlackApp, link: SlackLink, thread: SlackThread, event: Event, log: CaseLog) -> int:
    if (ask_id := answered_ask(event)) in thread.asked_in:
        _take_buttons_away(slack, link, thread, ask_id, log)
        return 1
    message = message_about(event, log, with_title=thread.thread_ts is None)
    if message is None:
        return 0
    ts = slack.post(
        link.sealed_token, link.channel_id, message, thread_ts=thread.thread_ts,
        # They're only watching the thread if this answers something they did there.
        also_in_channel="inbox_id" not in event.payload or not log.answers_slack(event),
    )
    is_first = thread.thread_ts is None
    thread.thread_ts = thread.thread_ts or ts
    where = {"ts": ts, "seq": event.seq, "has_title": is_first}
    thread.asked_in = thread.asked_in | {ask_id: where for ask_id in asks_in(event, log)}
    return 1


def _take_buttons_away(slack: SlackApp, link: SlackLink, thread: SlackThread, ask_id: str, log: CaseLog) -> None:
    where = thread.asked_in[ask_id]
    asked = next(event for event in log.events if event.seq == where["seq"])
    slack.update(link.sealed_token, link.channel_id, where["ts"], message_about(asked, log, with_title=where["has_title"]))
