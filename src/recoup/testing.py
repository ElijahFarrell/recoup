"""Helpers for running Recoup offline: a scripted fake model and small fixtures.

Used by the tests, and handy for local experiments without an API key.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk

from .browser import BrowserBusy, BrowserError, Control, NoPageOpen, Page, site_of
from .cases import open_case
from .constants import DEV_USER_ID, CaseType, InputKind, InputSource, LoginAsk
from .db import Database
from .inbox import enqueue_input
from .login_form import Credentials, LoginForm, SignInAttempt
from .people import add_person, personal_workspace_id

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

    def _stream(self, messages, stop=None, run_manager=None, **kwargs) -> Iterator[ChatGenerationChunk]:
        """The whole message, word by word. (The parent class drops tool calls when streaming.)"""
        message = self._generate(messages, stop=stop, run_manager=run_manager, **kwargs).generations[0].message
        words = [f"{word} " for word in message.content.split(" ")] if message.content else []
        if words:
            words[-1] = words[-1].removesuffix(" ")
        for word in words:
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=word, id=message.id))
            if run_manager:
                run_manager.on_llm_new_token(word, chunk=chunk)
            yield chunk
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="", id=message.id, tool_calls=message.tool_calls, usage_metadata=message.usage_metadata,
                response_metadata=message.response_metadata, chunk_position="last",
            )
        )


def scripted_model(script: Iterable[AIMessage | str]) -> ScriptedChatModel:
    messages = [AIMessage(content=entry) if isinstance(entry, str) else entry for entry in script]
    return ScriptedChatModel(messages=iter(messages))


def tool_call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def reply(text: str) -> AIMessage:
    return AIMessage(content=text)


def add_dev_user(database: Database) -> None:
    """A real database gets this one from its migrations."""
    with database.transaction() as session:
        add_person(session, user_id=DEV_USER_ID, email="", name="")


def make_case(database: Database, *, title: str = "Acme Health double charge", first_message: str | None = None) -> str:
    """Create a case owned by the dev user; optionally queue a first message. Returns the case id."""
    with database.transaction() as session:
        return open_case(
            session, workspace_id=personal_workspace_id(DEV_USER_ID), owner_id=DEV_USER_ID, title=title, case_type=CaseType.UNSORTED, source=InputSource.TEST,
            first_message={"text": first_message} if first_message else None,
        ).id


def say(database: Database, case_id: str, text: str) -> None:
    with database.transaction() as session:
        enqueue_input(session, case_id, InputKind.MESSAGE, {"text": text}, source=InputSource.TEST)


@dataclass(frozen=True)
class FakePage:
    """One page of a pretend website."""

    url: str
    text: str
    # The label of each button and link, by ref.
    controls: dict[str, str] = field(default_factory=dict)
    # Where a click on a ref leads: another page's url. Without one, the page stays.
    leads_to: dict[str, str] = field(default_factory=dict)
    # Fields only the user may fill in.
    secret_fields: frozenset[str] = frozenset()
    # A login form: what it asks for, what it accepts, and where that leads.
    asks_for: LoginAsk | None = None
    accepts: Credentials | None = None
    lets_in_to: str = ""


class FakeWebSearch:
    """Answers every question with the same text, and records what was asked."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.questions: list[str] = []

    def search(self, question: str) -> str:
        self.questions.append(question)
        return self.answer


class FakeBrowser:
    """A browser that only knows a few pages. Records what was pressed and typed."""

    def __init__(self, pages: list[FakePage]) -> None:
        self.pages = {page.url: page for page in pages}
        self.current: FakePage | None = None
        self.held_by: str | None = None
        self.clicked: list[str] = []
        self.typed: dict[str, str] = {}
        self.text_shown: list[str] = []

    def open(self, owner_id: str, case_id: str, url: str) -> Page:
        if self.held_by not in (None, case_id):
            raise BrowserBusy(self.held_by)
        self.held_by = case_id
        by_length = sorted(self.pages.values(), key=lambda page: len(page.url), reverse=True)
        self.current = next((page for page in by_length if url.rstrip("/").startswith(page.url.rstrip("/"))), None)
        if self.current is None:
            raise BrowserError(f"{url} can't be reached.")
        return self.read(owner_id, case_id)

    def read(self, owner_id: str, case_id: str) -> Page:
        page = self._page()
        self.text_shown.append(page.text)
        return Page(url=page.url, title=site_of(page.url), text=page.text)

    def find_control(self, owner_id: str, case_id: str, ref: str) -> Control:
        page = self._page()
        if ref not in page.controls:
            raise BrowserError(f"there is no {ref} on the page now. Look at it again.")
        return Control(label=page.controls[ref], site=site_of(page.url))

    def click(self, owner_id: str, case_id: str, ref: str, control: Control) -> None:
        page = self._page()
        self.clicked.append(control.label)
        self.current = self.pages[page.leads_to.get(ref, page.url)]

    def fill_in(self, owner_id: str, case_id: str, values: dict[str, str]) -> None:
        if self._page().secret_fields & values.keys():
            raise BrowserError("nothing filled in: that's for a password. Only the user types those: use hand_over_browser.")
        self.typed |= values

    def find_login_form(self, owner_id: str, case_id: str) -> LoginForm | None:
        page = self._page()
        return LoginForm(site_of(page.url), page.asks_for) if page.asks_for else None

    def sign_in(self, owner_id: str, case_id: str, site: str, credentials: Credentials) -> SignInAttempt:
        page = self._page()
        if page.asks_for is None or site_of(page.url) != site:
            return SignInAttempt(was_typed=False, form=self.find_login_form(owner_id, case_id))
        if credentials == page.accepts:
            self.current = self.pages[page.lets_in_to]
        return SignInAttempt(was_typed=True, form=self.find_login_form(owner_id, case_id))

    def close(self, owner_id: str) -> None:
        self.current = self.held_by = None

    def _page(self) -> FakePage:
        if self.current is None:
            raise NoPageOpen("no page is open. Use open_page.")
        return self.current
