"""Who has connected Slack. One Recoup account goes with one person in one Slack workspace."""

import logging

from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from ..db import Database, insert_once
from ..models import Case, Event, SlackLink, SlackThread, User
from .client import Installation, SlackApp, SlackError

logger = logging.getLogger("recoup.slack")


def connect(session: Session, slack: SlackApp, user_id: str, installation: Installation) -> SlackLink:
    link = session.get(SlackLink, user_id)
    if link is not None and (link.team_id, link.slack_user_id) == (installation.team_id, installation.slack_user_id):
        link.channel_id, link.sealed_token = installation.channel_id, slack.seal(installation.token)
        return link
    # Someone in Slack talks to one Recoup account: the one they connected last.
    for old_link in filter(None, (link, find_link(session, installation.team_id, installation.slack_user_id))):
        forget(session, old_link)
    link = SlackLink(
        user_id=user_id, team_id=installation.team_id, slack_user_id=installation.slack_user_id,
        channel_id=installation.channel_id, sealed_token=slack.seal(installation.token),
    )
    session.add(link)
    _start_from_now(session, user_id)
    return link


def disconnect(database: Database, slack: SlackApp, user_id: str) -> None:
    """Without anyone left in that Slack workspace, the app leaves it too."""
    with database.transaction() as session:
        link = session.get(SlackLink, user_id)
        if link is None:
            return
        forget(session, link)
        is_last = not session.scalar(select(exists().where(SlackLink.team_id == link.team_id)))
    if is_last:
        try:
            slack.uninstall(link.sealed_token)
        except SlackError:
            logger.warning("the app couldn't leave Slack workspace %s; its token is gone from here", link.team_id, exc_info=True)


def forget(session: Session, link: SlackLink) -> None:
    session.execute(delete(SlackThread).where(SlackThread.case_id.in_(select(Case.id).where(Case.owner_id == link.user_id))))
    session.delete(link)
    session.flush()


def forget_team(session: Session, team_id: str) -> None:
    """Someone removed the app in Slack."""
    for link in session.scalars(select(SlackLink).where(SlackLink.team_id == team_id)).all():
        forget(session, link)


def find_link(session: Session, team_id: str, slack_user_id: str) -> SlackLink | None:
    """Skips an account that's being deleted: its link goes last (see deletion.py)."""
    return session.scalars(
        select(SlackLink).join(User, User.id == SlackLink.user_id).where(SlackLink.team_id == team_id, SlackLink.slack_user_id == slack_user_id)
    ).first()


def _start_from_now(session: Session, user_id: str) -> None:
    """Cases from before connecting only write once something new happens, not their whole history."""
    last_seq = select(func.coalesce(func.max(Event.seq), 0)).where(Event.case_id == Case.id).scalar_subquery()
    for case_id, seq in session.execute(select(Case.id, last_seq).where(Case.owner_id == user_id)).all():
        insert_once(session, SlackThread(case_id=case_id, posted_seq=seq), SlackThread.case_id == case_id)
