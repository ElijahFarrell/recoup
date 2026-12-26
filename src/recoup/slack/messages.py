"""What a case says in Slack: only what needs the user, answers to what they wrote there, and how it ended.

One agent run becomes at most one message, with everything it asks for in it. A message is worked
out from the event log alone, so once something is answered it can be written again without its buttons.
"""

import json
from dataclasses import dataclass
from typing import Any

from ..constants import LIMIT_REACHED_TEXT, CaseStatus, Decision, EventKind, InputSource, SlackAction, StepOutcome
from ..models import Case, Event
from .client import Message

Block = dict[str, Any]

RUN_ENDS = {EventKind.RUN_FINISHED, EventKind.RUN_PARKED}
ASKS = {EventKind.APPROVAL_REQUESTED, EventKind.STEP_SUGGESTED}
# Where the agent stopped working on a case, or can't go on without the user.
WORTH_KNOWING = {CaseStatus.WON, CaseStatus.LOST, CaseStatus.CLOSED, CaseStatus.NEEDS_ATTENTION}

DECIDED_TEXT = {Decision.APPROVE: "You approved this.", Decision.REJECT: "You said no."}
STEP_ANSWER_TEXT = {StepOutcome.DONE: "You did this.", StepOutcome.STUCK: "You got stuck here."}
ADDRESS_FROM_WEB_TEXT = "I found this address on the web. Check that it's on the company's own website before you say yes."
DROPPED_TEXT = "Dropped, because something new came in."

# Slack's own limits are 150 and 12,000.
MAX_TITLE_CHARS = 150
MAX_REPLY_CHARS = 11_000
MAX_NOTIFICATION_CHARS = 300
# Slack folds long messages, and nobody should approve words they didn't see.
MAX_DRAFT_CHARS = 2_500


@dataclass(frozen=True)
class CaseLog:
    """Everything that happened on a case, oldest first."""

    case: Case
    events: list[Event]
    web_url: str

    @property
    def case_url(self) -> str:
        return f"{self.web_url}/cases/{self.case.id}"

    def run_ended_by(self, end: Event) -> list[Event]:
        """A run that was paused or crashed starts more than once, so it counts from its first start."""
        inbox_id = end.payload["inbox_id"]
        start = next(event.seq for event in self.events if event.kind == EventKind.RUN_STARTED and event.payload["inbox_id"] == inbox_id)
        return [event for event in self.events if start <= event.seq <= end.seq]

    def answers_slack(self, end: Event) -> bool:
        """Whether the run was about something the user wrote or pressed in Slack."""
        return any(
            event.kind == EventKind.INPUT_RECEIVED and event.payload["inbox_id"] == end.payload["inbox_id"] and event.payload["source"] == InputSource.SLACK
            for event in self.events
        )

    def answer_to(self, ask_id: str) -> str | None:
        return next((text for event in self.events if (text := _answer_text(event)) and id_of_ask(event) == ask_id), None)


def message_about(event: Event, log: CaseLog, *, with_title: bool) -> Message | None:
    """What to say about one event, or None for most of them."""
    if event.kind in RUN_ENDS:
        said = _about_run(event, log)
    elif problem := _problem_text(event, log):
        said = Message(problem, [_section(problem), _buttons(_open_button(log.case_url))])
    else:
        said = None
    if said is None:
        return None
    title = [{"type": "header", "text": _plain(log.case.title[:MAX_TITLE_CHARS])}] if with_title else []
    return Message(_escape(said.text[:MAX_NOTIFICATION_CHARS]), [*title, *said.blocks])


def message_about_feedback(count: int, case_types: list[str], web_url: str) -> Message:
    kinds = ", ".join(case_type.replace("_", " ") for case_type in case_types)
    text = f"{count} new thumbs down. Kind of case: {kinds}."
    return Message(text, [_section(text), _buttons(_link_button("Read it in Recoup", f"{web_url}/reports", SlackAction.OPEN_REPORTS))])


def asks_in(event: Event, log: CaseLog) -> list[str]:
    """The ids of what a message about this event asks for."""
    return [id_of_ask(ask) for ask in log.run_ended_by(event) if ask.kind in ASKS] if event.kind in RUN_ENDS else []


def answered_ask(event: Event) -> str | None:
    """The id of the ask this event settles, if it does."""
    return id_of_ask(event) if _answer_text(event) else None


def id_of_ask(event: Event) -> str:
    return event.payload.get("approval_id") or event.payload["step_id"]


def _about_run(end: Event, log: CaseLog) -> Message | None:
    run = log.run_ended_by(end)
    asks = [event for event in run if event.kind in ASKS]
    status = next((event.payload for event in reversed(run) if event.kind == EventKind.CASE_STATUS_CHANGED), None)
    needs_user = bool(asks) or (status is not None and (status["status"] in WORTH_KNOWING or bool(status.get("needed_from_user"))))
    if not needs_user and not log.answers_slack(end):
        return None
    # What it wrote between two steps is thinking out loud. The last one is meant for the user.
    text = next((event.payload["text"] for event in reversed(run) if event.kind == EventKind.AGENT_MESSAGE), status["summary"] if status else "")
    if not text and not asks:
        return None
    blocks = [{"type": "markdown", "text": text[:MAX_REPLY_CHARS]}] if text else []
    for ask in asks:
        blocks += _approval_blocks(ask, log) if ask.kind == EventKind.APPROVAL_REQUESTED else _step_blocks(ask, log)
    return Message(text or "Your OK is needed.", blocks)


def _problem_text(event: Event, log: CaseLog) -> str | None:
    if event.kind == EventKind.RUN_PAUSED:
        return f"{LIMIT_REACHED_TEXT[event.payload['limit']]} This case continues by itself after that."
    if event.kind == EventKind.INPUT_DEAD_LETTERED:
        return "I ran into a problem and couldn't finish this. Have a look in Recoup, or write to me again."
    if event.kind == EventKind.EMAIL_SEND_FAILED and event.payload["gave_up"]:
        return f"The email to {event.payload['to']} may not have gone out. Check your Sent folder before trying again."
    return None


def _answer_text(event: Event) -> str | None:
    match event.kind:
        case EventKind.APPROVAL_DECIDED:
            return DECIDED_TEXT[event.payload["decision"]]
        case EventKind.STEP_FINISHED:
            return STEP_ANSWER_TEXT[event.payload["outcome"]]
        case EventKind.APPROVAL_REPLACED | EventKind.STEP_REPLACED:
            return DROPPED_TEXT
        case _:
            return None


# ---------- things to answer ----------


def _approval_blocks(ask: Event, log: CaseLog) -> list[Block]:
    action = ask.payload["action_requests"][0]
    question, details = _question(action["name"], action["args"] | _shown_instead(ask.payload))
    if ask.payload.get("address_from_web"):
        details.append(_section(ADDRESS_FROM_WEB_TEXT))
    if answer := log.answer_to(id_of_ask(ask)):
        return [*details, _note(answer)]
    if sum(len(str(value)) for value in action["args"].values()) > MAX_DRAFT_CHARS:
        return [_section(f"{question} It's too long to show here, so read it in Recoup first."), _buttons(_open_button(log.case_url))]
    yes, no = ("Send it", "Don't send") if action["name"] == "send_email" else ("Yes", "No")
    return [
        *details,
        _section(question),
        _buttons(
            _button(yes, SlackAction.APPROVE, ask, style="primary"), _button(no, SlackAction.REJECT, ask), _open_button(log.case_url),
        ),
    ]


def _shown_instead(payload: dict[str, Any]) -> dict[str, Any]:
    """What an email really goes out with, where that isn't up to the agent."""
    shown = {"from_address": payload.get("from_address")}
    return shown | ({"subject": payload["reply_subject"]} if payload.get("reply_subject") else {})


def _question(tool: str, args: dict[str, Any]) -> tuple[str, list[Block]]:
    """The words come from the agent, so they go in blocks that Slack doesn't read any markup in."""
    match tool:
        case "send_email":
            sender = f"From {args['from_address']}\n" if args["from_address"] else ""
            return "OK to send this?", [
                {
                    "type": "rich_text",
                    "elements": [
                        {"type": "rich_text_section", "elements": [_text(f"{sender}To {args['to_address']}\n"), _text(args["subject"], bold=True)]},
                        {"type": "rich_text_quote", "elements": [_text(args["body"])]},
                    ],
                }
            ]
        case "press_final_button":
            return f"Press “{args['button']}” on {args['site']}?", [_section(args["what_happens"])]
        case "open_page":
            return f"Open {args['url']}?", []
        case "search_web":
            return f"Search the web for “{args['question']}”?", []
        case _:
            return "Can I look this up in your accounts?", []


def _step_blocks(ask: Event, log: CaseLog) -> list[Block]:
    step = ask.payload
    texts = [{"type": "rich_text_section", "elements": [_text(f"{step['title']}\n", bold=True), _text(step["instructions"])]}]
    if step["text_to_paste"]:
        texts.append({"type": "rich_text_preformatted", "elements": [_text(step["text_to_paste"])]})
    blocks: list[Block] = [{"type": "rich_text", "elements": texts}]
    if answer := log.answer_to(id_of_ask(ask)):
        return [*blocks, _note(answer)]
    if step.get("connector") or step.get("in_browser"):  # both need Recoup's own page
        return [*blocks, _buttons(_open_button(log.case_url))]
    link = [_link_button("Open the page", step["url"], SlackAction.OPEN_PAGE)] if step["url"] else []
    return [
        *blocks,
        _buttons(*link, _button("Done", SlackAction.STEP_DONE, ask, style="primary"), _button("I got stuck", SlackAction.STEP_STUCK, ask)),
    ]


# ---------- Slack's block shapes ----------


def _text(text: str, *, bold: bool = False) -> Block:
    # Slack refuses an empty one.
    return {"type": "text", "text": text or " ", **({"style": {"bold": True}} if bold else {})}


def _plain(text: str) -> Block:
    return {"type": "plain_text", "text": text, "emoji": False}


def _section(text: str) -> Block:
    return {"type": "section", "text": _plain(text)}


def _note(text: str) -> Block:
    return {"type": "context", "elements": [_plain(text)]}


def _buttons(*buttons: Block) -> Block:
    return {"type": "actions", "elements": list(buttons)}


def _button(label: str, action: SlackAction, ask: Event, *, style: str | None = None) -> Block:
    value = json.dumps({"case_id": ask.case_id, "ask_id": id_of_ask(ask)})
    return {"type": "button", "text": _plain(label), "action_id": action, "value": value, **({"style": style} if style else {})}


def _open_button(case_url: str) -> Block:
    return _link_button("Open in Recoup", case_url, SlackAction.OPEN_CASE)


def _link_button(label: str, url: str, action: SlackAction) -> Block:
    return {"type": "button", "text": _plain(label), "action_id": action, "url": url}


def _escape(text: str) -> str:
    """For the notification, where Slack would read <!channel> and links."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
