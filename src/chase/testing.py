"""Helpers for running Chase offline: a scripted fake model and small fixtures.

Used by the tests, and handy for local experiments without an API key.
"""

from collections.abc import Iterable

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from .constants import EventKind, InputKind, InputSource
from .db import Database
from .events import append_event
from .inbox import enqueue_input
from .models import Case

CRASH = "__crash__"
"""Put this in a script to make that model call raise, as if the worker process died."""


class SimulatedCrash(RuntimeError):
    pass


class ScriptedChatModel(GenericFakeChatModel):
    """Replays a fixed list of AI messages, ignoring what the agent sends it.

    A `CRASH` entry raises SimulatedCrash on that call, then the script continues.
    """

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        result = super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
        if result.generations[0].message.content == CRASH:
            raise SimulatedCrash("simulated crash during a model call")
        return result


def scripted_model(script: Iterable[AIMessage | str]) -> ScriptedChatModel:
    messages = [AIMessage(content=entry) if isinstance(entry, str) else entry for entry in script]
    return ScriptedChatModel(messages=iter(messages))


def tool_call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def reply(text: str) -> AIMessage:
    return AIMessage(content=text)


def make_case(database: Database, *, title: str = "Acme Health double charge", first_message: str | None = None) -> str:
    """Create a case owned by the dev user; optionally queue a first message. Returns the case id."""
    with database.transaction() as session:
        case = Case(owner_id="dev-user", title=title)
        session.add(case)
        session.flush()
        append_event(session, case.id, EventKind.CASE_CREATED, {"title": title})
        if first_message:
            enqueue_input(session, case.id, InputKind.MESSAGE, {"text": first_message}, source=InputSource.TEST)
        return case.id
