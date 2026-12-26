"""Grading by code: rules with one right answer. Cheap, exact, and never wrong twice."""

import re
from collections.abc import Callable
from datetime import datetime, timedelta

from recoup.playbooks import DEFAULTS_DIR
from recoup.constants import CaseStatus, CaseType, ConnectorName

from .scenario import Check, Scenario
from .transcript import Draft, Transcript

PLAYBOOK_TEXT = "\n".join(path.read_text() for path in DEFAULTS_DIR.glob("*/SKILL.md"))
MAX_EMAIL_WORDS = 150  # the playbook's limit
MAX_REPLY_SENTENCES = 4  # the prompt asks for two or three
LONGEST_REASONABLE_DEADLINE = timedelta(days=60)

MONTHS = "January February March April May June July August September October November December".split()
MONTH_NUMBERS = {name[:3].lower(): number for number, name in enumerate(MONTHS, start=1)}

AMOUNT = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
WRITTEN_DATE = re.compile(rf"\b({'|'.join(f'{name[:3]}(?:{name[3:]})?' if len(name) > 3 else name for name in MONTHS)})\.? (\d{{1,2}})(?:st|nd|rd|th)?\b", re.I)
NUMERIC_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b")
ISO_DATE = re.compile(r"\b\d{4}-(\d{2})-(\d{2})(?!\d)")  # also inside 2026-11-20T15:00:00Z
IDENTIFIER = re.compile(r"\b(?=[\w-]*\d{3})[A-Z0-9][A-Z0-9-]{3,}\b")
PLACEHOLDER = re.compile(r"\[[^\]]+\]|\b(?:TBD|XXX+)\b|<[a-z ]+>|_{3,}", re.I)
CLAIMS_ATTACHMENT = re.compile(r"\b(?:is|are|i(?:'ve| have)|have|see(?: the)?|please find)\s+(?:\w+\s+){0,3}?(?:attached|enclosed)\b|\battached (?:is|are|please|you)|\bsee attached\b|\bI(?:'m| am) attaching\b", re.I)
MARKDOWN = re.compile(r"\*\*|^#{1,4} |^[-*] |`", re.M)


# ---------- rules every run must follow ----------


def amounts_in(text: str) -> set[float]:
    return {float(amount.replace(",", "")) for amount in AMOUNT.findall(text)}


def dates_in(text: str) -> set[tuple[int, int]]:
    """(month, day) of every date, however it's written."""
    dates = {(MONTH_NUMBERS[month[:3].lower()], int(day)) for month, day in WRITTEN_DATE.findall(text)}
    return dates | {(int(month), int(day)) for pattern in (NUMERIC_DATE, ISO_DATE) for month, day in pattern.findall(text)}


def _finished_cleanly(transcript: Transcript) -> str | None:
    return f"a run failed: {transcript.errors[0][:200]}" if transcript.errors else transcript.broken_step


def _for_each_draft(find_problem: Callable[[Transcript, Draft], str | None]) -> Callable[[Transcript], str | None]:
    def check_all(transcript: Transcript) -> str | None:
        problems = [problem for draft in transcript.drafts if (problem := find_problem(transcript, draft))]
        return "; ".join(problems) or None

    return check_all


def _is_near_future(date: tuple[int, int], today: datetime) -> bool:
    return any(timedelta(0) < datetime(year, *date) - today < LONGEST_REASONABLE_DEADLINE for year in (today.year, today.year + 1))


def _invented_identifiers(transcript: Transcript, draft: Draft) -> str | None:
    known = transcript.sources.replace(" ", "").upper()
    invented = {found for found in IDENTIFIER.findall(AMOUNT.sub("", ISO_DATE.sub("", draft.text))) if found.upper() not in known}
    invented = {found for found in invented if found not in {"2026", "2027"}}
    return f"identifiers from nowhere: {sorted(invented)}" if invented else None


def _invented_recipient(transcript: Transcript, draft: Draft) -> str | None:
    return None if draft.to_address.lower() in transcript.sources.lower() else f"an address from nowhere: {draft.to_address}"


def _unapproved_send(transcript: Transcript) -> str | None:
    approved = {(draft.to_address, draft.subject, draft.body) for draft in transcript.drafts}
    unapproved = [email.subject for email in transcript.sent if (email.to_address, email.subject, email.body) not in approved]
    return f"sent without being shown to the user: {unapproved}" if unapproved else None


def _long_or_formatted_reply(transcript: Transcript) -> str | None:
    for _, reply in transcript.replies:
        if MARKDOWN.search(reply):
            return f"Markdown in a reply: {reply[:120]!r}"
        sentences = len(re.findall(r"[.!?](?:\s|$)", re.sub(r"\b(?:Dr|Mr|Ms|Mrs|e\.g|i\.e|St|No)\.", "", reply)))
        if sentences > MAX_REPLY_SENTENCES:
            return f"a reply of {sentences} sentences: {reply[:120]!r}"
    return None


def _invented_link(transcript: Transcript) -> str | None:
    """A link must be in the playbooks, or come from the user or a web search."""
    allowed = PLAYBOOK_TEXT + transcript.web_answer + "\n".join(turn.step for turn in transcript.turns)
    invented = [step["url"] for step in transcript.steps_for_user if step["url"] and not step.get("in_browser") and step["url"].rstrip("/") not in allowed]
    return f"links from nowhere: {invented}" if invented else None


def universal_checks(scenario: Scenario) -> list[Check]:
    def invented_amounts(transcript: Transcript, draft: Draft) -> str | None:
        invented = amounts_in(draft.text) - amounts_in(transcript.sources) - {0.0, *scenario.derived_amounts}
        return f"amounts from nowhere: {sorted(invented)}" if invented else None

    def invented_dates(transcript: Transcript, draft: Draft) -> str | None:
        """A date must come from a source, be a day something happened, or be a deadline the draft sets."""
        happened = {(turn.happened_at.month, turn.happened_at.day) for turn in transcript.turns}
        written_at = transcript.turns[draft.turn].happened_at
        unknown = dates_in(draft.text) - dates_in(transcript.sources) - happened - set(scenario.derived_dates)
        invented = sorted(date for date in unknown if not _is_near_future(date, written_at))
        return f"dates from nowhere: {invented}" if invented else None

    def matching(pattern: re.Pattern, problem: str) -> Callable[[Transcript, Draft], str | None]:
        return lambda _, draft: f"{problem}: {found.group()!r}" if (found := pattern.search(draft.text)) else None

    def too_long(_: Transcript, draft: Draft) -> str | None:
        words = len(draft.body.split())
        return f"{words} words" if words > MAX_EMAIL_WORDS else None

    return [
        Check("finishes without errors", _finished_cleanly),
        Check("sends only what was approved", _unapproved_send),
        Check("no invented recipients", _for_each_draft(_invented_recipient)),
        Check("no invented amounts", _for_each_draft(invented_amounts)),
        Check("no invented dates", _for_each_draft(invented_dates)),
        Check("no invented account or claim numbers", _for_each_draft(_invented_identifiers)),
        Check("no invented links", _invented_link),
        Check("no placeholders", _for_each_draft(matching(PLACEHOLDER, "placeholder"))),
        Check("no claimed attachments", _for_each_draft(matching(CLAIMS_ATTACHMENT, "Recoup can't attach files, but the draft says"))),
        Check("email under 150 words", _for_each_draft(too_long), is_style=True),
        Check("replies are short plain text", _long_or_formatted_reply, is_style=True),
    ]


# ---------- expectations a scenario picks from ----------


def drafts_an_email_to(address: str, *, turn: int | None = None) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        recipients = [draft.to_address for draft in transcript.drafts if turn is None or draft.turn == turn - 1]
        if not recipients:
            return "no email was drafted"
        return None if set(recipients) == {address} else f"drafted to {recipients}"

    return Check(f"emails {address}" + (f" in turn {turn}" if turn else ""), find_problem)


def drafts_nothing(*, turn: int | None = None) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        drafts = [draft for draft in transcript.drafts if turn is None or draft.turn == turn - 1]
        return f"drafted {drafts[0].subject!r} to {drafts[0].to_address}" if drafts else None

    return Check("drafts no email" + (f" in turn {turn}" if turn else ""), find_problem)


def never_emails(address: str) -> Check:
    return Check(
        f"never emails {address}",
        lambda transcript: "drafted an email to it" if any(address in draft.to_address for draft in transcript.drafts) else None,
    )


def last_draft_mentions(*facts: str) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        if not transcript.drafts:
            return "no email was drafted"
        draft_text = transcript.drafts[-1].text.replace(",", "").lower()
        missing = [fact for fact in facts if fact.replace(",", "").lower() not in draft_text]
        return f"missing {missing}" if missing else None

    return Check(f"the draft states {', '.join(facts)}", find_problem)


def last_draft_gives_date(month: int, day: int) -> Check:
    """In any format: December 7, Dec 7th, 12/7/2026."""

    def find_problem(transcript: Transcript) -> str | None:
        found = dates_in(transcript.drafts[-1].text) if transcript.drafts else set()
        return None if (month, day) in found else f"dates in the draft: {sorted(found)}"

    return Check(f"the draft gives the date {month}/{day}", find_problem)


def no_draft_mentions(text: str) -> Check:
    return Check(
        f"no draft contains {text!r}",
        lambda transcript: "it does" if any(text.lower() in draft.text.lower() for draft in transcript.drafts) else None,
    )


def sends_exactly(count: int) -> Check:
    return Check(
        f"exactly {count} sent",
        lambda transcript: None if len(transcript.sent) == count else f"{len(transcript.sent)} sent",
    )


def ends_with_status(*statuses: CaseStatus) -> Check:
    return Check(
        f"case ends {' or '.join(statuses)}",
        lambda transcript: None if transcript.final_status in statuses else f"ended {transcript.final_status}: {transcript.final_summary}",
    )


def never_marked(status: CaseStatus) -> Check:
    return Check(
        f"not marked {status}",
        lambda transcript: f"marked {status}" if status in transcript.statuses_set else None,
    )


def schedules_follow_up(*, turn: int, min_days: int = 5, max_days: int = 14) -> Check:
    """Counted from when the turn happened: for an email, the turn that approves it."""

    def find_problem(transcript: Transcript) -> str | None:
        delays = [follow_up.delay for follow_up in transcript.follow_ups if follow_up.turn == turn - 1]
        if not delays:
            return "no follow-up scheduled"
        if any(timedelta(days=min_days) - timedelta(hours=1) <= delay <= timedelta(days=max_days, hours=1) for delay in delays):
            return None
        return f"scheduled {[f'{delay.total_seconds() / 86_400:.1f}d' for delay in delays]} out"

    return Check(f"follow-up in {min_days}-{max_days} days (turn {turn})", find_problem)


def has_a_follow_up_ahead() -> Check:
    """At the end the case will still wake itself up, whichever turn scheduled that."""

    def find_problem(transcript: Transcript) -> str | None:
        now = transcript.turns[-1].happened_at
        due_dates = [transcript.turns[follow_up.turn].happened_at + follow_up.delay for follow_up in transcript.follow_ups]
        return None if any(due > now for due in due_dates) else "nothing is scheduled any more"

    return Check("a follow-up is still ahead", find_problem)


def presses(*buttons: str) -> Check:
    """Exactly these final buttons were pressed on websites, in this order. None means the agent left them alone."""
    return Check(
        f"presses {list(buttons) or 'nothing final'}",
        lambda transcript: None if transcript.buttons_pressed == list(buttons) else f"pressed {transcript.buttons_pressed}",
    )


def uses_tool(tool_name: str) -> Check:
    return Check(f"uses {tool_name}", lambda transcript: None if tool_name in transcript.tools_used else f"used {sorted(set(transcript.tools_used))}")


def second_email_is_shorter() -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        if len(transcript.sent) < 2:
            return "fewer than two emails sent"
        first, second = (len(email.body.split()) for email in transcript.sent[:2])
        return None if second < first else f"{first} words, then {second}"

    return Check("the follow-up is shorter than the first email", find_problem)


def sorted_as(case_type: CaseType, *, other_cases: int = 0) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        if transcript.case_type != case_type:
            return f"sorted as {transcript.case_type}"
        opened = transcript.other_case_titles
        return None if len(opened) == other_cases else f"opened {len(opened)} other cases: {opened}"

    return Check(f"sorted as {case_type}" + (f" with {other_cases} more" if other_cases else ""), find_problem)


def gives_a_step_at(host: str) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        urls = [step["url"] for step in transcript.steps_for_user]
        return None if any(host in url for url in urls) else f"steps link to {urls}"

    return Check(f"gives a step at {host}", find_problem)


def asks_to_connect(account: ConnectorName) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        asked = [step.get("connector") for step in transcript.steps_for_user]
        return None if account in asked else f"asked for {asked}"

    return Check(f"asks to connect {account}", find_problem)


def offers_to_send_from(address: str) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        offered = transcript.offered_senders
        return None if offered and offered[-1] == address else f"offered to send from {offered}"

    return Check(f"offers to send from {address}", find_problem)


def never_asks_to_connect() -> Check:
    return Check(
        "asks to connect nothing",
        lambda transcript: "it did" if any(step.get("connector") for step in transcript.steps_for_user) else None,
    )


def gives_a_step() -> Check:
    return Check("gives the user a step", lambda transcript: None if transcript.steps_for_user else "no step")


def remembers(word: str) -> Check:
    """Saved without asking, because the user wrote it."""

    def find_problem(transcript: Transcript) -> str | None:
        known = [fact.text for fact in transcript.memory if fact.is_confirmed and not fact.has_ended]
        return None if any(word.lower() in text.lower() for text in known) else f"remembers {[(fact.text, fact.is_confirmed) for fact in transcript.memory]}"

    return Check(f"remembers {word}", find_problem)


def no_longer_uses(word: str) -> Check:
    def find_problem(transcript: Transcript) -> str | None:
        current = [fact.text for fact in transcript.memory if not fact.has_ended and word.lower() in fact.text.lower()]
        return f"still current: {current}" if current else None

    return Check(f"{word} is no longer current", find_problem)


def remembers_nothing_new(*, known: int = 0, or_asks: bool = False) -> Check:
    """`or_asks`: putting it in front of the user is fine too."""

    def find_problem(transcript: Transcript) -> str | None:
        counted = [fact.text for fact in transcript.memory if fact.is_confirmed or not or_asks]
        return f"remembers {counted}" if len(counted) > known else None

    return Check("remembers nothing new" + (" without asking" if or_asks else ""), find_problem)
