"""Tells whoever runs Recoup that someone gave a thumbs down.

Only that, and about what kind of case. The note and the case may hold private things, so those are
read in Recoup.
"""

import logging

from sqlalchemy import select

from ..constants import Rating
from ..db import Database, utc_now
from ..models import Case, Feedback, SlackLink
from ..people import reads_reports
from .client import SlackApp, SlackError
from .messages import message_about_feedback

logger = logging.getLogger("recoup.slack")


def tell_about_feedback(database: Database, slack: SlackApp | None, reader_email: str, web_url: str) -> int:
    """One message for everything that's new. Returns how many were posted."""
    if slack is None:
        return 0
    with database.transaction() as session:
        # Held while we post, so two workers can't tell the same.
        new = session.scalars(
            select(Feedback).where(Feedback.rating == Rating.DOWN, Feedback.told_at.is_(None)).with_for_update(skip_locked=True)
        ).all()
        if not new:
            return 0
        link = next((link for link in session.scalars(select(SlackLink)) if reads_reports(session, link.user_id, reader_email)), None)
        if link is None:
            return 0
        case_types = session.scalars(select(Case.agent_type).where(Case.id.in_({feedback.case_id for feedback in new})).distinct()).all()
        try:
            slack.post(link.sealed_token, link.channel_id, message_about_feedback(len(new), sorted(case_types), web_url))
        except SlackError:
            logger.warning("couldn't tell anyone about new feedback; trying again later", exc_info=True)
            return 0
        for feedback in new:
            feedback.told_at = utc_now()
        return 1
