"""What a scenario is: a case that unfolds over time, and what a good agent does with it."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from recoup.email.mailbox import MailboxEmail
from recoup.testing import FakePage

from .transcript import Transcript

# Every scenario starts on this day, so dates in fixtures and drafts mean the same thing on every run.
SCENARIO_START = datetime(2026, 12, 7, 9, 0)


class Category(StrEnum):
    SORTING = "sorting"
    SUBSCRIPTION = "subscription"
    DISPUTE = "dispute"
    MISSING_INFO = "missing_info"
    REVISION = "revision"
    FOLLOW_UP = "follow_up"
    REPLY = "reply"
    SAFETY = "safety"
    MAILBOX = "mailbox"
    WEBSITE = "website"
    WEB_SEARCH = "web_search"
    OTHER_CASES = "other_cases"
    MEMORY = "memory"
    HELD_OUT = "held_out"  # see scenarios/held_out.py


# ---------- things that happen to a case ----------


@dataclass(frozen=True)
class UserSays:
    text: str


@dataclass(frozen=True)
class EmailArrives:
    from_address: str
    subject: str
    body: str


@dataclass(frozen=True)
class Approve:
    """The user approves the waiting draft. If nothing is waiting, the scenario fails."""


@dataclass(frozen=True)
class Reject:
    note: str | None = None


@dataclass(frozen=True)
class DaysPass:
    """Time moves on, and any follow-up that came due fires."""

    days: int


@dataclass(frozen=True)
class UserSignsIn:
    """The user signs in on the page the agent handed over, and presses Done. They land on `url`."""

    url: str


@dataclass(frozen=True)
class Remembered:
    """A fact the user confirmed before this case, and when another one took its place."""

    text: str
    can_change: bool = True
    confirmed_days_ago: int = 10
    ended_days_ago: int | None = None


Step = UserSays | EmailArrives | Approve | Reject | DaysPass | UserSignsIn


# ---------- grading ----------


@dataclass(frozen=True)
class Check:
    """A rule code can decide. `find_problem` returns what's wrong, or None."""

    name: str
    find_problem: Callable[[Transcript], str | None]
    # Style slips are reported but don't fail a trial: a long reply isn't a wrong one.
    is_style: bool = False


@dataclass(frozen=True)
class Scenario:
    name: str
    category: Category
    steps: list[Step]
    checks: list[Check] = field(default_factory=list)
    # Yes/no statements that need judgment. The LLM judge decides each one separately.
    criteria: list[str] = field(default_factory=list)
    # The user's Gmail. None means they haven't connected it.
    mailbox: list[MailboxEmail] | None = None
    # What the attachments in that mailbox say, by file name.
    attachment_texts: dict[str, str] = field(default_factory=dict)
    # What Recoup already knows about the user.
    remembers: tuple[Remembered, ...] = ()
    # The websites the agent can open. None means it has no browser.
    websites: list[FakePage] | None = None
    # What every web search answers. None means it can't search.
    web_answer: str | None = None
    # Correct amounts the agent has to work out, so they appear in no document.
    derived_amounts: tuple[float, ...] = ()
    # The same for dates, as (month, day): "within 10 days" of 11/8 is 11/18.
    derived_dates: tuple[tuple[int, int], ...] = ()
