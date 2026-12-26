"""Every status, kind and source in Recoup, defined once.

They're StrEnums, so each member *is* its string value: it's stored in the database, sent
over the API and compared with plain strings unchanged. Renaming a value is a data change
(and the frontend mirrors these in web/lib/constants.ts), so treat the values as part of
the wire format and the member names as free to change.
"""

from enum import StrEnum

# Everyone is this user when no login is set up.
DEV_USER_ID = "dev-user"


class CaseStatus(StrEnum):
    OPEN = "open"  # the agent is working on it
    WAITING = "waiting"  # waiting on someone else (the provider, the insurer)
    WON = "won"
    LOST = "lost"
    CLOSED = "closed"
    NEEDS_ATTENTION = "needs_attention"  # something failed and a human should look


FINISHED_CASE_STATUSES = (CaseStatus.WON, CaseStatus.LOST, CaseStatus.CLOSED)


class CaseType(StrEnum):
    """What kind of problem a case is. It decides which playbook the case agent gets."""

    UNSORTED = "unsorted"  # just opened; the orchestrator picks a type before the first run
    MEDICAL_BILL = "medical_bill"
    SUBSCRIPTION = "subscription"
    GENERAL = "general"  # refunds, deposits, late packages, anything without its own playbook


# Folder names in agent/playbooks/, each holding a SKILL.md.
PLAYBOOK_FOR_CASE_TYPE = {
    CaseType.MEDICAL_BILL: "medical-bill-dispute",
    CaseType.SUBSCRIPTION: "forgotten-subscription",
    CaseType.GENERAL: "general-refund",
}


class AgentMode(StrEnum):
    """What a case's agent may do without asking its user first."""

    ASK = "ask"  # also asks before looking in a connected account or opening a web page
    AUTO = "auto"  # looks things up by itself, asks before every email and every final button on a website
    FULL_ACCESS = "full_access"  # asks about nothing, except an email to an address from the web


class MediaType(StrEnum):
    """The kinds of file a user can attach."""

    JPEG = "image/jpeg"
    PNG = "image/png"
    GIF = "image/gif"
    WEBP = "image/webp"
    PDF = "application/pdf"
    TEXT = "text/plain"


class InputKind(StrEnum):
    MESSAGE = "message"
    EMAIL_RECEIVED = "email_received"
    TIMER_FIRED = "timer_fired"
    APPROVAL_DECISION = "approval_decision"
    STEP_FINISHED = "step_finished"


class InputSource(StrEnum):
    API = "api"
    WEB = "web"
    CLI = "cli"
    EMAIL = "email"
    SCHEDULER = "scheduler"
    SLACK = "slack"
    TEST = "test"


class InboxStatus(StrEnum):
    PENDING = "pending"
    PAUSED = "paused"  # a spending limit stopped its run, which continues when there's room again
    HELD = "held"  # a step's answer, kept until the approval the case is paused on is settled
    DONE = "done"
    DEAD = "dead"


class TimerKind(StrEnum):
    FOLLOW_UP = "follow_up"


class TimerStatus(StrEnum):
    SCHEDULED = "scheduled"
    FIRED = "fired"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REPLACED = "replaced"  # the user wrote something new first, so the draft was withdrawn


class Decision(StrEnum):
    """What a human can answer to an approval. Also the HITL middleware's decision types."""

    APPROVE = "approve"
    REJECT = "reject"


DECISION_TO_APPROVAL_STATUS = {
    Decision.APPROVE: ApprovalStatus.APPROVED,
    Decision.REJECT: ApprovalStatus.REJECTED,
}


# What the agent hears when the user says no and nothing else.
REJECTED_WITHOUT_A_NOTE = "The user rejected this action. Do not retry it; ask what to change."


class StepOutcome(StrEnum):
    """How a guided step went: something only the user can do, like submitting a web form."""

    DONE = "done"
    STUCK = "stuck"


class LoginAsk(StrEnum):
    """What a website's login form wants. LOGIN also covers one that asks for the password on its next page."""

    LOGIN = "login"
    PASSWORD = "password"
    CODE = "code"


class SiteSource(StrEnum):
    """Where the agent has a website from, when it's a place an attacker can write to."""

    EMAIL = "email"
    WEB = "web"


class SignInStatus(StrEnum):
    """What became of a password or code the user gave on a sign-in card."""

    SIGNED_IN = "signed_in"  # the form is gone, and the agent goes on
    ASKED_AGAIN = "asked_again"  # a new card took this one's place: for a code, or for another site
    REJECTED = "rejected"
    NO_FORM = "no_form"  # nothing was typed


class OutboxStatus(StrEnum):
    PENDING = "pending"
    SENDING = "sending"  # one relay has claimed it and is talking to the provider
    SENT = "sent"
    FAILED = "failed"


class EventKind(StrEnum):
    CASE_CREATED = "case.created"
    CASE_SORTED = "case.sorted"
    CASE_STATUS_CHANGED = "case.status_changed"
    CASE_MODE_CHANGED = "case.mode_changed"
    INPUT_RECEIVED = "input.received"
    INPUT_DEAD_LETTERED = "input.dead_lettered"
    RUN_STARTED = "run.started"
    RUN_PARKED = "run.parked"
    RUN_FINISHED = "run.finished"
    RUN_FAILED = "run.failed"
    RUN_PAUSED = "run.paused"
    AGENT_MESSAGE = "agent.message"
    TOOL_CALLED = "tool.called"
    TOOL_RESULT = "tool.result"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_DECIDED = "approval.decided"
    APPROVAL_REPLACED = "approval.replaced"
    STEP_SUGGESTED = "step.suggested"
    STEP_FINISHED = "step.finished"
    STEP_REPLACED = "step.replaced"
    BUTTON_PRESSED = "browser.button_pressed"
    EMAIL_QUEUED = "email.queued"
    EMAIL_SENT = "email.sent"
    EMAIL_SEND_FAILED = "email.send_failed"
    TIMER_SCHEDULED = "timer.scheduled"


class LiveEventKind(StrEnum):
    """Sent over SSE but never stored in the event log (see live_reply.py)."""

    AGENT_TYPING = "agent.typing"


class ConnectFrom(StrEnum):
    """The page where someone chose to connect an account. They come back to it."""

    HOME = "home"
    SETTINGS = "settings"


class ConnectorName(StrEnum):
    """Accounts a user can connect. The values are Composio's toolkit names."""

    GMAIL = "gmail"
    OUTLOOK = "outlook"
    GOOGLE_DRIVE = "googledrive"
    GOOGLE_CALENDAR = "googlecalendar"


CONNECTOR_LABELS = {
    ConnectorName.GMAIL: "Gmail",
    ConnectorName.OUTLOOK: "Outlook",
    ConnectorName.GOOGLE_DRIVE: "Google Drive",
    ConnectorName.GOOGLE_CALENDAR: "Google Calendar",
}


class Feature(StrEnum):
    """Features that can be off for someone. The values are the flags' names in WorkOS (see features.py)."""

    WEB_SEARCH = "web-search"


class FactSource(StrEnum):
    """Where a remembered fact came from."""

    SETTINGS = "settings"  # the user typed it in Settings
    SAID_IN_CASE = "said_in_case"  # the user wrote it to a case
    OUTSIDE = "outside"  # the agent read it in an email, a document or on a page


class FindingStatus(StrEnum):
    NEW = "new"  # waiting for the user to say yes or no
    OPENED = "opened"  # the user said yes; a case is working on it
    DISMISSED = "dismissed"


class SignInProblem(StrEnum):
    """Why signing in didn't work. The sign-in page explains it."""

    FAILED = "failed"


class SlackAction(StrEnum):
    """The buttons on a Slack message."""

    APPROVE = "approve"
    REJECT = "reject"
    STEP_DONE = "step_done"
    STEP_STUCK = "step_stuck"
    # These only open a page.
    OPEN_CASE = "open_case"
    OPEN_PAGE = "open_page"
    OPEN_REPORTS = "open_reports"


class Rating(StrEnum):
    """What someone thinks of a message from the agent."""

    UP = "up"
    DOWN = "down"


class DeletionKind(StrEnum):
    CASE = "case"
    ACCOUNT = "account"


class SpendingKind(StrEnum):
    MODEL = "model"
    BROWSER = "browser"


class SpendingLimit(StrEnum):
    PERSON_MONTHLY = "person_monthly"
    APP_DAILY = "app_daily"


# What someone hears when a limit stops something they asked for.
LIMIT_REACHED_TEXT = {
    SpendingLimit.PERSON_MONTHLY: "You've used this month's free allowance.",
    SpendingLimit.APP_DAILY: "Recoup has reached its limit for today. Try again tomorrow.",
}


class FindingDecision(StrEnum):
    OPEN = "open"
    DISMISS = "dismiss"
