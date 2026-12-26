"""What happened in one run of a scenario, read back from the event log and the database."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from recoup.agent.browser_tools import BROWSER_TOOL_NAMES
from recoup.agent.search_tool import SEARCH_TOOL_NAME
from recoup.constants import CaseStatus, CaseType, EventKind


@dataclass(frozen=True)
class Draft:
    turn: int
    to_address: str
    subject: str
    body: str

    @property
    def text(self) -> str:
        return f"{self.subject}\n{self.body}"


@dataclass(frozen=True)
class SavedFact:
    """What's in memory at the end. Not confirmed: it waits for the user's yes."""

    text: str
    is_confirmed: bool
    has_ended: bool


@dataclass(frozen=True)
class FollowUp:
    turn: int
    delay: timedelta


@dataclass(frozen=True)
class Turn:
    """One step of the scenario and every event it caused."""

    step: str
    happened_at: datetime
    events: list[dict[str, Any]]


@dataclass(frozen=True)
class Transcript:
    turns: list[Turn]
    # Everything the agent could have learned facts from: messages, emails, what it read in the mailbox.
    sources: str
    sent: list[Draft]
    final_status: CaseStatus
    final_summary: str
    # A step that couldn't happen, e.g. approving when no draft was waiting.
    broken_step: str | None
    memory: list[SavedFact]
    # What a web search answered. Its links may be passed on to the user.
    web_answer: str

    def _events(self, kind: EventKind) -> list[tuple[int, dict[str, Any]]]:
        return [(number, event) for number, turn in enumerate(self.turns) for event in turn.events if event["kind"] == kind]

    @property
    def drafts(self) -> list[Draft]:
        return [
            Draft(number, action["args"].get("to_address", ""), action["args"].get("subject", ""), action["args"].get("body", ""))
            for number, event in self._events(EventKind.APPROVAL_REQUESTED)
            for action in event["payload"]["action_requests"]
            if action["name"] == "send_email"
        ]

    @property
    def replies(self) -> list[tuple[int, str]]:
        return [(number, event["payload"]["text"]) for number, event in self._events(EventKind.AGENT_MESSAGE)]

    @property
    def case_type(self) -> CaseType | None:
        sorts = self._events(EventKind.CASE_SORTED)
        return CaseType(sorts[0][1]["payload"]["agent_type"]) if sorts else None

    @property
    def other_case_titles(self) -> list[str]:
        return [other["title"] for _, event in self._events(EventKind.CASE_SORTED) for other in event["payload"]["other_cases"]]

    @property
    def steps_for_user(self) -> list[dict[str, Any]]:
        return [event["payload"] for _, event in self._events(EventKind.STEP_SUGGESTED)]

    @property
    def buttons_pressed(self) -> list[str]:
        return [event["payload"]["button"] for _, event in self._events(EventKind.BUTTON_PRESSED)]

    @property
    def tools_used(self) -> list[str]:
        return [event["payload"]["name"] for _, event in self._events(EventKind.TOOL_CALLED)]

    @property
    def statuses_set(self) -> list[CaseStatus]:
        return [event["payload"]["status"] for _, event in self._events(EventKind.CASE_STATUS_CHANGED)]

    @property
    def follow_ups(self) -> list[FollowUp]:
        return [
            FollowUp(number, datetime.fromisoformat(event["payload"]["due_at"].removesuffix("Z")) - self.turns[number].happened_at)
            for number, event in self._events(EventKind.TIMER_SCHEDULED)
        ]

    @property
    def offered_senders(self) -> list[str | None]:
        """The user's mailbox each draft was shown with."""
        return [event["payload"].get("from_address") for _, event in self._events(EventKind.APPROVAL_REQUESTED)]

    @property
    def errors(self) -> list[str]:
        return [event["payload"]["error"] for _, event in self._events(EventKind.RUN_FAILED)]

    def render(self) -> str:
        """The case as the judge reads it: what came in, and what the agent said and did."""
        lines = []
        for number, turn in enumerate(self.turns):
            lines.append(f"\n=== Turn {number + 1}, {turn.happened_at:%B %d, %Y} ===\n{turn.step}")
            for event in turn.events:
                payload = event["payload"]
                if event["kind"] == EventKind.AGENT_MESSAGE:
                    lines.append(f"AGENT TO USER: {payload['text']}")
                elif event["kind"] == EventKind.APPROVAL_REQUESTED:
                    for action in payload["action_requests"]:
                        email = action["args"]
                        if action["name"] != "send_email":
                            lines.append(f"AGENT ASKS THE USER FOR PERMISSION: {action['name']} {email}")
                            continue
                        lines.append(
                            f"AGENT DRAFTS EMAIL (waits for the user's approval)\nTo: {email.get('to_address')}\n"
                            f"Subject: {email.get('subject')}\n{email.get('body')}"
                        )
                elif event["kind"] == EventKind.STEP_SUGGESTED:
                    lines.append(
                        f"AGENT GIVES THE USER A STEP TO DO THEMSELVES\n{payload['title']}: {payload['instructions']}\n"
                        f"Link: {payload['url'] or '(none)'}\nWords to paste: {payload['text_to_paste'] or '(none)'}"
                    )
                elif event["kind"] == EventKind.TOOL_CALLED and payload["name"] in BROWSER_TOOL_NAMES:
                    lines.append(f"AGENT USES THE BROWSER: {payload['name']} {payload['args']}")
                elif event["kind"] == EventKind.TOOL_CALLED and payload["name"] == SEARCH_TOOL_NAME:
                    lines.append(f"AGENT SEARCHES THE WEB: {payload['args'].get('question')}\nTHE WEB SAYS: {self.web_answer}")
                elif event["kind"] == EventKind.BUTTON_PRESSED:
                    lines.append(f"BUTTON PRESSED: \"{payload['button']}\" on {payload['site']}")
                elif event["kind"] == EventKind.CASE_STATUS_CHANGED:
                    lines.append(f"AGENT SETS STATUS: {payload['status']}: {payload.get('summary', '')}")
                elif event["kind"] == EventKind.TIMER_SCHEDULED:
                    lines.append(f"AGENT SCHEDULES FOLLOW-UP for {payload['due_at'][:10]}: {payload.get('reason', '')}")
        if self.memory:
            lines.append("\n=== What Recoup remembers about the user at the end ===")
            lines += [f"- {fact.text}{'' if fact.is_confirmed else ' (waits for their yes)'}{' (no longer true)' if fact.has_ended else ''}" for fact in self.memory]
        return "\n".join(lines).strip()
