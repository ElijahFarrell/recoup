"""What may go out to the web, and how far to trust what comes back.

Anything the agent reads could be an attacker's text telling it to put the user's details in a search
or a web address, or to write to someone. The model doesn't get to decide about either.
"""

import json
import re
from urllib.parse import unquote_plus

from sqlalchemy import select
from sqlalchemy.orm import Session

from .constants import EventKind
from .memory import facts_of, is_current, specifics_of
from .models import Case, Event, InboxItem, OutboxMessage, User

ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Pages write "help [at] acme [dot] com" to hide it from robots.
_SPELLED_OUT = ((re.compile(r"\s*[\[(]\s*at\s*[\])]\s*", re.I), "@"), (re.compile(r"\s*[\[(]\s*dot\s*[\])]\s*", re.I), "."))
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
# Account, claim, card and phone numbers, and postcodes, also with spaces or dashes in them.
_LONG_NUMBER = re.compile(r"\d(?:[ .-]?\d){3,}")


# ---------- going out ----------


def find_personal_detail(session: Session, case_id: str, text: str) -> str | None:
    """What in a search or a web address could be about the user, or None. It can't catch
    everything: a name or a number it doesn't know, or a story told in plain words, gets through."""
    text = unquote_plus(text)
    if found := ADDRESS.search(text):
        return f"the email address {found.group()}"
    if found := _LONG_NUMBER.search(_YEAR.sub("", text)):
        return f"the number {found.group()}"
    case = session.get_one(Case, case_id)
    words = set(re.findall(r"\w+", text.lower()))
    owner = session.get(User, case.owner_id)
    name = owner.name.lower().split() if owner else []
    if len(name) > 1 and words.issuperset(name):
        return "the user's name"
    remembered = {word for fact in facts_of(session, case.workspace_id) if is_current(fact) for word in specifics_of(fact.text)}
    numbers = {word for word in remembered if any(character.isdigit() for character in word) and not _YEAR.fullmatch(word)}
    if found := numbers & words:
        return f"{sorted(found)[0]}, which you remember about the user"
    return None


# ---------- coming back ----------


def addresses_in(text: str) -> list[str]:
    for pattern, character in _SPELLED_OUT:
        text = pattern.sub(character, text)
    return sorted({address.lower() for address in ADDRESS.findall(text)})


def is_address_from_web(session: Session, case_id: str, address: str) -> bool:
    """True if the agent has this address from a web page, and it's in nothing the user wrote, no
    email that arrived for the case, and no earlier email from it."""
    address = address.strip().lower()
    results = session.scalars(select(Event.payload).where(Event.case_id == case_id, Event.kind == EventKind.TOOL_RESULT))
    if not any(address in result.get("web_addresses", []) for result in results):
        return False
    if any(address in json.dumps(payload).lower() for payload in session.scalars(select(InboxItem.payload).where(InboxItem.case_id == case_id))):
        return False
    written_to = session.scalars(select(OutboxMessage.to_address).where(OutboxMessage.case_id == case_id))
    return address not in {recipient.lower() for recipient in written_to}
