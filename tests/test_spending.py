"""What running costs is written down, and a limit pauses a case without losing anything."""

from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy import select

import recoup.files
import recoup.inbox
import recoup.spending
from recoup.api import create_app
from recoup.approvals import decide
from recoup.browser import KernelBrowser
from recoup.constants import DEV_USER_ID, Decision, InputSource, SpendingKind, SpendingLimit
from recoup.email.mailbox import SearchResult
from recoup.models import Approval, Event, InboxItem, Spending, User
from recoup.spending import BROWSER_COST, MODEL_CALL_GUESS, LimitReached, SpendingLimits, charge_for_browser, model_cost
from recoup.testing import CRASH, make_case, reply, say, tool_call

HAIKU = "anthropic/claude-haiku-5.5"
EMAIL = {"to_address": "billing@acme.example", "subject": "Double charge", "body": "Please refund $340. Sam"}
LIMITS = SpendingLimits(person_monthly_dollars=0.50, app_daily_dollars=1.00)


@pytest.fixture(autouse=True)
def today(monkeypatch):
    """A clock for spending alone: today.value = ... moves it."""
    clock = SimpleNamespace(value=datetime(2026, 12, 30, 15))
    monkeypatch.setattr(recoup.spending, "utc_now", lambda: clock.value)
    return clock


def spend(database, dollars: float, user_id: str = DEV_USER_ID, at: datetime = datetime(2026, 12, 30, 9)) -> None:
    with database.transaction() as session:
        session.add(Spending(user_id=user_id, kind=SpendingKind.MODEL, cost_micros=round(dollars * 1_000_000), created_at=at))


def with_usage(message: AIMessage, input_tokens: int, output_tokens: int) -> AIMessage:
    message.usage_metadata = {"input_tokens": input_tokens, "output_tokens": output_tokens, "total_tokens": input_tokens + output_tokens}
    message.response_metadata = {"model_name": HAIKU}
    return message


def limited(worker, limits: SpendingLimits = LIMITS):
    worker.spending_limits = limits
    return worker


def kinds_of(database, case_id: str) -> list[str]:
    with database.transaction() as session:
        return list(session.scalars(select(Event.kind).where(Event.case_id == case_id).order_by(Event.seq)))


def input_statuses(database, case_id: str) -> list[str]:
    with database.transaction() as session:
        return list(session.scalars(select(InboxItem.status).where(InboxItem.case_id == case_id).order_by(InboxItem.id)))


def spending_rows(database) -> list[Spending]:
    with database.transaction() as session:
        return list(session.scalars(select(Spending).order_by(Spending.id)))


# ---------- writing it down ----------


def test_the_price_of_a_model_call():
    usage = {"input_tokens": 10_000, "output_tokens": 1_000, "total_tokens": 11_000}
    assert model_cost(HAIKU, usage) == 1_750  # $0.00125 in, $0.0005 out
    assert model_cost(HAIKU, usage | {"input_token_details": {"cache_read": 8_000}}) == 830
    assert model_cost(HAIKU, usage | {"input_tokens": 200_000}) == 127_500  # long prompts cost five times as much


def test_every_model_call_of_a_run_is_recorded(database, make_worker):
    case_id = make_case(database, first_message="hi")
    make_worker([with_usage(tool_call("get_case_overview", {}, "c1"), 10_000, 1_000), with_usage(reply("done"), 10_000, 0)]).run_until_idle()
    rows = spending_rows(database)
    assert [(row.user_id, row.case_id, row.model, row.cost_micros) for row in rows] == [
        (DEV_USER_ID, case_id, HAIKU, 1_750), (DEV_USER_ID, case_id, HAIKU, 1_250),
    ]


def test_a_subagents_calls_are_recorded_too(database, make_worker):
    make_case(database, first_message="hi")
    ask_auditor = tool_call("task", {"description": "Compare these.", "subagent_type": "bill-auditor"}, "c1")
    make_worker([with_usage(ask_auditor, 1, 0), with_usage(reply("They match."), 2, 0), with_usage(reply("done"), 3, 0)]).run_until_idle()
    assert [row.input_tokens for row in spending_rows(database)] == [1, 2, 3]


def test_a_failed_call_costs_nothing_and_one_without_usage_counts_as_the_guess(database, make_worker):
    make_case(database, first_message="hi")
    worker = make_worker([CRASH, "done"])
    worker.run_once()
    assert spending_rows(database) == []
    with database.transaction() as session:
        session.scalars(select(InboxItem)).one().not_before = None
    worker.run_until_idle()
    assert [row.cost_micros for row in spending_rows(database)] == [MODEL_CALL_GUESS]


# ---------- running out ----------


def test_out_of_allowance_pauses_before_the_model_is_called_and_continues_next_month(database, make_worker, today):
    spend(database, 0.50)
    case_id = make_case(database, first_message="They charged me twice")
    worker = limited(make_worker(["On it."]))
    worker.run_until_idle()

    assert input_statuses(database, case_id) == ["paused"]
    assert len(spending_rows(database)) == 1
    with database.transaction() as session:
        paused = session.scalars(select(Event).where(Event.kind == "run.paused")).one()
        assert paused.payload["limit"] == SpendingLimit.PERSON_MONTHLY
        assert paused.payload["renews_at"] == "2027-01-01T00:00:00Z"
    assert not worker._has_pending_work()  # or a serverless worker would wait for it until it's cut off

    today.value = datetime(2027, 1, 1, 13)
    worker.run_until_idle()
    assert input_statuses(database, case_id) == ["done"]
    said = [message.content for message in worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"] if message.type == "human"]
    assert len([text for text in said if "charged me twice" in text]) == 1


def test_an_email_you_approve_goes_out_even_when_nothing_is_left(database, make_worker, connector):
    case_id = make_case(database, first_message="hi")
    worker = limited(make_worker([tool_call("send_email", EMAIL, "c1"), "Sent."]))
    worker.run_until_idle()
    spend(database, 0.50)
    with database.transaction() as session:
        decide(session, session.scalars(select(Approval)).one().id, Decision.APPROVE, via=InputSource.TEST, by=DEV_USER_ID)
    worker.run_until_idle()
    assert [email.to_address for email in connector.sent] == ["billing@acme.example"]
    assert input_statuses(database, case_id) == ["done", "paused"]


def test_what_arrives_during_a_pause_waits_its_turn(database, make_worker, today):
    spend(database, 0.50)
    case_id = make_case(database, first_message="first")
    worker = limited(make_worker(["one", "two"]))
    worker.run_until_idle()
    say(database, case_id, "second")
    worker.run_until_idle()
    assert input_statuses(database, case_id) == ["paused", "pending"]
    assert not worker._has_pending_work()

    today.value = datetime(2027, 1, 1, 13)
    worker.run_until_idle()
    messages = worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"]
    spoken = [message.content.split("] ")[-1] for message in messages if message.type in ("human", "ai") and "<skill" not in message.content]
    assert spoken == ["first", "one", "second", "two"]


def test_the_whole_app_has_a_daily_limit(database, make_worker, today):
    spend(database, 1.00, user_id="user_someone_else")
    case_id = make_case(database, first_message="hi")
    worker = limited(make_worker(["Hello."]))
    worker.run_until_idle()
    assert input_statuses(database, case_id) == ["paused"]
    today.value = datetime(2026, 12, 31, 13)
    worker.run_until_idle()
    assert input_statuses(database, case_id) == ["done"]


def test_some_people_have_no_limit(database, make_worker):
    with database.transaction() as session:
        session.get_one(User, DEV_USER_ID).email = "Owner@test"
    spend(database, 5)
    case_id = make_case(database, first_message="hi")
    limited(make_worker(["Hello."]), SpendingLimits(0.50, 1.00, frozenset({"owner@test"}))).run_until_idle()
    assert input_statuses(database, case_id) == ["done"]


def test_calls_that_are_still_running_count(database):
    """Otherwise many cases started at once could all pass the check before any of them has paid."""
    spend(database, 0.49)
    meter = recoup.spending.SpendingMeter(database, LIMITS, user_id=DEV_USER_ID)
    meter.on_chat_model_start({}, [], run_id="first")
    with pytest.raises(LimitReached):
        meter.on_chat_model_start({}, [], run_id="second")


# ---------- browsers, files and the API ----------


def test_opening_a_browser_costs_and_is_refused_when_nothing_is_left(database):
    opened = []
    kernel = SimpleNamespace(browsers=SimpleNamespace(create=lambda **_: opened.append(1) or SimpleNamespace(session_id="s")), profiles=SimpleNamespace(create=lambda **_: None))
    kernel.with_options = lambda **_: kernel
    browser = KernelBrowser(kernel, before_opening=lambda owner_id, case_id: charge_for_browser(database, LIMITS, owner_id, case_id))
    browser._start(DEV_USER_ID, "case_1")
    assert [row.cost_micros for row in spending_rows(database)] == [BROWSER_COST]
    spend(database, 0.50)
    with pytest.raises(LimitReached):
        browser._start(DEV_USER_ID, "case_1")
    assert len(opened) == 1


def test_the_api_says_how_much_is_used(database):
    client = TestClient(create_app(database, limits=LIMITS))
    assert client.get("/allowance").json() == {"used_percent": 0, "renews_at": "2027-01-01T00:00:00Z"}
    spend(database, 0.10)
    assert client.get("/allowance").json()["used_percent"] == 20
    assert TestClient(create_app(database)).get("/allowance").json()["used_percent"] is None


def test_scanning_email_is_refused_when_nothing_is_left(database):
    class SpendingOrchestrator:
        def spot_charges(self, emails, meter):
            meter.on_chat_model_start({}, [], run_id="scan")

    spend(database, 0.50)
    accounts = SimpleNamespace(mailbox=SimpleNamespace(search=lambda *_: SearchResult([SimpleNamespace(message_id="m")])))
    client = TestClient(create_app(database, accounts=accounts, orchestrator=SpendingOrchestrator(), limits=LIMITS))
    refused = client.post("/findings/scan")
    assert (refused.status_code, refused.json()["detail"]) == (429, "You've used this month's free allowance.")


def test_nobody_can_fill_the_database_with_files_or_cases(database, monkeypatch):
    monkeypatch.setattr(recoup.files, "MAX_BYTES_PER_PERSON", 5)
    monkeypatch.setattr(recoup.inbox, "MAX_CASES_PER_DAY", 1)
    client = TestClient(create_app(database))
    assert [client.post("/files", params={"name": "a.txt"}, content=b"abc").status_code for _ in range(2)] == [201, 415]
    assert [client.post("/cases", json={"title": "x"}).status_code for _ in range(2)] == [201, 429]
