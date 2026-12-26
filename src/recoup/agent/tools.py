"""The case agent's own tools.

Who and which case come from the runtime context, which the worker sets and the model can't
see or change. Tools that touch the world never act directly: send_email writes an outbox
row, schedule_follow_up writes a timer row. Both derive an idempotency key from the tool
call id, so a replayed step finds its own earlier write.

The read-only tools for connected accounts are in connector_tools.py.
"""

import json
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Any

from langchain.tools import ToolRuntime, tool
from langchain_core.messages import AIMessage
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..approvals import find_approved
from ..cases import amount_at_stake as dollars_at_stake
from ..cases import set_case_status
from ..constants import AgentMode, ApprovalStatus, CaseStatus, ConnectorName, Feature, TimerKind, TimerStatus
from ..db import Database, utc_now
from ..leases import Claim, assert_lease_held
from ..memory import FactRefused, confirm_from_case, remember_from_case, stale_facts_used, was_shown
from ..models import Approval, Case, OutboxMessage, Timer
from ..outbox import MailboxGone, idempotency_key_for, is_connected, pick_sender, queue_email
from ..steps import suggest_step
from ..timers import schedule_timer
from ..web_safety import is_address_from_web

MAX_AMOUNT = 10_000_000


@dataclass
class RecoupContext:
    """Set by the worker for each run."""

    case_id: str
    database: Database
    claim: Claim | None = None
    # The accounts this case's user has connected. Decides which connector tools the model sees.
    connected: frozenset[ConnectorName] = frozenset(ConnectorName)
    # What's switched on for this case's user. Decides which other tools the model sees.
    features: frozenset[Feature] = frozenset(Feature)
    # What this run may do without asking. Fixed for the whole run (see runner.mode_to_finish_in).
    mode: AgentMode = AgentMode.AUTO


def _tool_call_id(runtime: ToolRuntime[RecoupContext]) -> str:
    if not runtime.tool_call_id:
        raise RuntimeError("tool called outside a tool call; no id to derive an idempotency key from")
    return runtime.tool_call_id


def find_draft_problem(context: RecoupContext, to_address: str, subject: str, body: str, from_address: str) -> str | None:
    """Why a draft can't be sent as it is, or None. Such a draft isn't worth the user's time."""
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", to_address):
        return f"{to_address!r} isn't an email address. Ask the user for the real one."
    if placeholder := re.search(r"\[[^\]]+\]", f"{subject}\n{body}"):
        return f"it still has the placeholder {placeholder.group()}. Fill it in, or leave that part out."
    with context.database.transaction() as session:
        try:
            sender = pick_sender(session, context.case_id, to_address, from_address)
        except MailboxGone as gone:
            return str(gone)
        # Left to itself, the model skips from_address, and the default would go out unnoticed.
        if len(sender.options) > 1 and from_address not in sender.options:
            return (
                f"the user has several mailboxes: {', '.join(sender.options)}. Call send_email again with from_address: the `mailbox` "
                f"the receipt or bill is in, or {sender.address}, their default, if it's in none of them."
            )
        stale = stale_facts_used(session, context.case_id, {"to_address": to_address, "subject": subject, "body": body})
    if stale:
        facts = "; ".join(f"{fact.id}: {fact.text}" for fact in stale)
        return f"it uses something the user hasn't confirmed for a while ({facts}). Ask them if it's still true, then call confirm_fact."
    return None


def _is_next_to_a_waiting_email(runtime: ToolRuntime[RecoupContext]) -> bool:
    """True if this call was made together with an email the user still has to approve."""
    latest = next(message for message in reversed(runtime.state["messages"]) if isinstance(message, AIMessage))
    return any(call["name"] == send_email.name and waits_for_approval(runtime.context, call["args"]) for call in latest.tool_calls)


def is_ready_to_send(context: RecoupContext, email: dict[str, Any]) -> bool:
    """Whether send_email would take this draft. These are the model's raw arguments, before
    anything has checked them, so any could be missing or not text."""
    return find_draft_problem(context, *(str(email.get(name, "")) for name in ("to_address", "subject", "body", "from_address"))) is None


def waits_for_approval(context: RecoupContext, email: dict[str, Any]) -> bool:
    """Whether the user has to say yes to this call first. With a problem in it, send_email refuses it and nobody has to."""
    if not is_ready_to_send(context, email):
        return False
    with context.database.transaction() as session:
        return _needs_approval(session, context, {name: email[name] for name in ("to_address", "subject", "body")})


def _needs_approval(session: Session, context: RecoupContext, email: dict[str, Any]) -> bool:
    """Always, except with full access. There, only for an address from the web, which a planted page could
    have put there. Once shown, a draft keeps needing their answer, or a "no" could turn into a send."""
    if context.mode != AgentMode.FULL_ACCESS:
        return True
    return was_shown(session, context.case_id, email) or is_address_from_web(session, context.case_id, email["to_address"])


@tool
def send_email(to_address: str, subject: str, body: str, runtime: ToolRuntime[RecoupContext], from_address: str = "") -> str:
    """Send a plain-text email on the user's behalf. Unless they gave you full access, they approve it first.

    If you've been in touch with this address in this case, it goes out as a reply in that conversation, under
    the conversation's own subject.
    It can't carry files, so never write that something is attached. Offer to send a copy instead.

    Args:
        to_address: Recipient email address.
        subject: Subject line. Include the account or claim number when there is one.
        body: Plain-text body, written in the user's voice and signed with their name.
        from_address: Needed if they connected several mailboxes: the `mailbox` the receipt or bill is in, or the one
            they asked for. They can change it when they approve.
    """
    if problem := find_draft_problem(runtime.context, to_address, subject, body, from_address):
        return f"Not sent, and the user didn't see it: {problem}"
    context = runtime.context
    with context.database.transaction() as session:
        # The pause for approval comes first and normally guarantees this. But it skips a draft with a
        # problem, and a call made next to this one, like confirm_fact, can solve that problem since.
        email = {"to_address": to_address, "subject": subject, "body": body}
        needs_approval = _needs_approval(session, context, email)
        approved = find_approved(session, context.case_id, email) if needs_approval else None
        if needs_approval and approved is None:
            return "Not sent: the user hasn't seen this draft yet. Call send_email again with the same email, by itself, to show it to them."
        if approved and approved.from_address and not is_connected(session, context.case_id, approved.from_address):
            return f"Not sent: {approved.from_address} isn't connected any more. Ask the user to connect it again, or which other account to use."
        message = queue_email(
            session,
            case_id=context.case_id,
            from_address=approved.from_address if approved else pick_sender(session, context.case_id, to_address, from_address).address,
            to_address=to_address,
            subject=subject,
            body=body,
            idempotency_key=idempotency_key_for(context.case_id, _tool_call_id(runtime)),
            claim=context.claim,
        )
        sent_from = f" from {message.from_address}" if message.from_address else ""
    approval = "The user approved it" if needs_approval else "Sent without review, under full access"
    return f"{approval}. Queued as outbox #{message.id}; it goes out shortly{sent_from}. Do not send it again."


@tool
def schedule_follow_up(days_from_now: float, reason: str, runtime: ToolRuntime[RecoupContext]) -> str:
    """Wake this case up later, for example to follow up if nobody has replied.

    Args:
        days_from_now: How long to wait, in days. Fractions are fine.
        reason: What to check or do when the timer fires.
    """
    context = runtime.context
    if _is_next_to_a_waiting_email(runtime):
        return "Not scheduled: your email is still waiting for approval. Once send_email returns, schedule this if it's still needed."
    due_at = utc_now() + timedelta(days=days_from_now)
    with context.database.transaction() as session:
        timer = schedule_timer(
            session,
            case_id=context.case_id,
            due_at=due_at,
            kind=TimerKind.FOLLOW_UP,
            payload={"reason": reason},
            idempotency_key=idempotency_key_for(context.case_id, _tool_call_id(runtime)),
            claim=context.claim,
        )
    return f"Follow-up #{timer.id} scheduled for {due_at:%Y-%m-%d %H:%M} UTC: {reason}"


@tool
def ask_user_to_do(title: str, instructions: str, runtime: ToolRuntime[RecoupContext], url: str = "", text_to_paste: str = "") -> str:
    """Give the user a step only they can take: submit a web form, use a chat, click cancel in
    their account, make a call. They see it as a card with a Done button, and you hear back.

    Args:
        title: The step in a few words, e.g. "Request a refund from Apple".
        instructions: Where to click and what to choose, in one to three short sentences.
        url: The https page to do it on. Only one from the playbook or the user, or a company's own page that
            search_web found. Never one from an email, and never a guess. Leave empty if you don't have it.
        text_to_paste: The exact words for a form, chat or call, ready to use. Leave empty if none are needed.
    """
    if url and not url.startswith("https://"):
        return "Not shown: the url must start with https://. Leave it empty if you don't have a real one."
    context = runtime.context
    with context.database.transaction() as session:
        suggest_step(
            session, case_id=context.case_id, step_id=_tool_call_id(runtime), claim=context.claim,
            step={"title": title, "instructions": instructions, "url": url, "text_to_paste": text_to_paste},
        )
    return "The user can see the step now. You'll hear when they've done it or got stuck."


@tool
def update_case_status(
    status: CaseStatus,
    summary: str,
    runtime: ToolRuntime[RecoupContext],
    needed_from_user: str = "",
    amount_at_stake: Annotated[float, Field(ge=0, le=MAX_AMOUNT)] | None = None,
) -> str:
    """Record where the case stands. The user sees it next to the conversation, so write it to them.

    Args:
        status: open (working on it), waiting (on someone else), won, lost, closed, or
            needs_attention (stuck: the user has to step in).
        summary: What has happened so far, in one or two sentences, e.g. "Disputed the $340 duplicate
            charge; waiting on Acme Health." Call the user "you", never "the user".
        needed_from_user: The one thing you need them to tell or send you, in a few words, e.g. "The
            email on your Starz account." Leave empty if you need nothing, or only their answer to an
            email or a step they already see.
        amount_at_stake: The dollars they want back, once you know the exact figure. Correct it when
            it turns out different. Leave empty if it hasn't changed.
    """
    context = runtime.context
    with context.database.transaction() as session:
        assert_lease_held(session, context.claim)
        if amount_at_stake is not None:
            session.get_one(Case, context.case_id).amount_cents = round(amount_at_stake * 100)
        set_case_status(session, context.case_id, status, summary, needed_from_user=needed_from_user)
    return f"Case is now {status}."


@tool
def get_case_overview(runtime: ToolRuntime[RecoupContext]) -> str:
    """The case's current status, emails sent or queued, scheduled follow-ups and pending approvals."""
    context = runtime.context
    with context.database.transaction() as session:
        case = session.get_one(Case, context.case_id)
        emails = session.scalars(select(OutboxMessage).where(OutboxMessage.case_id == case.id)).all()
        timers = session.scalars(select(Timer).where(Timer.case_id == case.id, Timer.status == TimerStatus.SCHEDULED)).all()
        approvals = session.scalars(select(Approval).where(Approval.case_id == case.id, Approval.status == ApprovalStatus.PENDING)).all()
        overview = {
            "title": case.title,
            "status": case.status,
            "summary": case.summary,
            "amount_at_stake": dollars_at_stake(case),
            "emails": [
                {"to": email.to_address, "subject": email.subject, "status": email.status,
                 "sent_at": email.sent_at.isoformat() + "Z" if email.sent_at else None}
                for email in emails
            ],
            "scheduled_follow_ups": [
                {"due_at": timer.due_at.isoformat() + "Z", **timer.payload} for timer in timers
            ],
            "pending_approvals": len(approvals),
        }
    return json.dumps(overview, indent=2)


@tool
def remember_fact(fact: str, can_change: bool, runtime: ToolRuntime[RecoupContext], user_quote: str = "", replaces_fact_id: str = "") -> str:
    """Remember something lasting about the user, for all their cases. If it's only in an email, a
    document or on a page, the user is asked first and nothing is saved until they say yes.

    Args:
        fact: One short sentence to the user, e.g. "Your insurer is BlueCross." Only what's true
            now, without the history. Keep their own words for names and numbers.
        can_change: True if it may stop being true one day: an insurer, an address, a card. False for
            the rest, like how they sign or an old account number.
        user_quote: Where the user wrote this themself, copied exactly from their message. Leave it
            empty if they didn't, or if they only pasted or attached it.
        replaces_fact_id: The id of the remembered fact this takes the place of, if any.
    """
    context = runtime.context
    try:
        with context.database.transaction() as session:
            assert_lease_held(session, context.claim)
            saved = remember_from_case(
                session, context.case_id, fact, can_change=can_change, quote=user_quote, replaces_id=replaces_fact_id or None,
                idempotency_key=idempotency_key_for(context.case_id, _tool_call_id(runtime)),
            )
    except FactRefused as refusal:
        return f"Not saved. {refusal}"
    if saved.confirmed_at is None:
        return "Not saved yet: the user didn't write that themself, so they see a card asking whether to remember it. Don't ask them again."
    return "Saved. Their other cases know it too."


@tool
def confirm_fact(fact_id: str, user_quote: str, runtime: ToolRuntime[RecoupContext]) -> str:
    """Record that the user just told you a remembered fact is still true. If it has changed, use
    remember_fact with replaces_fact_id instead. Wait for the result before you call send_email.

    Args:
        fact_id: The fact's id.
        user_quote: Their answer, copied exactly from their message.
    """
    context = runtime.context
    try:
        with context.database.transaction() as session:
            assert_lease_held(session, context.claim)
            confirm_from_case(session, context.case_id, fact_id, user_quote)
    except FactRefused as refusal:
        return f"Not confirmed. {refusal}"
    return "Confirmed as of today."


CASE_TOOLS = [send_email, ask_user_to_do, schedule_follow_up, update_case_status, get_case_overview, remember_fact, confirm_fact]
