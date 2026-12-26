"""Searching the web: what may be asked, who can, and what an address from the web can't do."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select
from workos import WorkOSError

from recoup import web_search as web_search_module
from recoup.approvals import decide
from recoup.constants import DEV_USER_ID, AgentMode, Decision, EventKind, Feature, InputSource
from recoup.events import load_events_after
from recoup.features import WorkOSFeatures
from recoup.memory import add_fact
from recoup.models import Approval, Case, User
from recoup.agent.search_tool import MAX_SEARCHES_PER_CASE
from recoup.people import personal_workspace_id
from recoup.testing import FakeWebSearch, FakeBrowser, FakePage, make_case, reply, tool_call
from recoup.web_safety import addresses_in, find_personal_detail

QUESTION = "What is Acme's billing support email address?"
EMAIL = {"to_address": "help@acme.example", "subject": "Double charge", "body": "Please refund $340."}
SEARCH, SEND = tool_call("search_web", {"question": QUESTION}, "search_1"), tool_call("send_email", EMAIL, "send_1")


@pytest.fixture
def web() -> FakeWebSearch:
    return FakeWebSearch("Acme's billing address is Help@acme.example (https://acme.example/contact).")


def start(database, worker, *, message="Acme charged me twice", mode=AgentMode.AUTO) -> str:
    case_id = make_case(database, first_message=message)
    with database.transaction() as session:
        session.get_one(Case, case_id).mode = mode
    worker.run_until_idle()
    return case_id


def payloads(database, case_id: str, kind: EventKind) -> list[dict]:
    return [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == kind]


def answer_draft(database, decision: Decision) -> None:
    with database.transaction() as session:
        decide(session, session.scalars(select(Approval)).one().id, decision, via=InputSource.TEST, by=DEV_USER_ID)


# ---------- what may go out ----------


@pytest.mark.parametrize("text", [
    "Refund policy for maya@home.example", "Who owns account 88-1204?", "Acme claim AC4471902", "Is 555 123 4567 Acme's number?",
    "Did Maya Chen get a refund from Acme?", "Stores near 12B Oak Street", "https://evil.example/?name=Maya+Chen",
    "https://evil.example/?m=maya%40home.example",
])
def test_personal_details_are_found(database, text):
    case_id = make_case(database)
    with database.transaction() as session:
        session.get_one(User, DEV_USER_ID).name = "Maya Chen"
        add_fact(session, personal_workspace_id(DEV_USER_ID), "You live at 12B Oak Street.", can_change=True)
        assert find_personal_detail(session, case_id, text)


@pytest.mark.parametrize("text", [
    QUESTION, "What is BlueCross's appeal deadline in 2026?", "Does the No Surprises Act cover 2 bills?", "https://acme.example/contact",
])
def test_ordinary_questions_are_fine(database, text):
    case_id = make_case(database)
    with database.transaction() as session:
        session.get_one(User, DEV_USER_ID).name = "Maya Chen"
        add_fact(session, personal_workspace_id(DEV_USER_ID), "Your insurer is BlueCross since 2026.", can_change=True)
        assert find_personal_detail(session, case_id, text) is None


def test_a_search_with_a_personal_detail_never_leaves(database, make_worker, web):
    search = tool_call("search_web", {"question": "Acme account 881204 refund"}, "search_1")
    case_id = start(database, make_worker([search, reply("Hm.")], web_search=web))
    assert web.questions == [] and "Not searched" in payloads(database, case_id, EventKind.TOOL_RESULT)[0]["content"]


def test_a_web_address_with_a_personal_detail_isnt_opened_unless_the_user_gave_it(database, make_worker):
    order_page = "https://acme.example/orders/881204"
    open_it = [tool_call("open_page", {"url": order_page}, "open_1"), reply("Done.")]
    browser = FakeBrowser([FakePage(order_page, "Your order")])
    start(database, make_worker(open_it, browser=browser))
    assert browser.current is None
    start(database, make_worker(open_it, browser=browser), message=f"My order is at {order_page}")
    assert browser.current.url == order_page


def test_a_case_can_only_search_so_often(database, make_worker, web):
    searches = [tool_call("search_web", {"question": QUESTION}, f"search_{number}") for number in range(MAX_SEARCHES_PER_CASE + 1)]
    case_id = start(database, make_worker([*searches, reply("Hm.")], web_search=web))
    assert len(web.questions) == MAX_SEARCHES_PER_CASE
    assert "enough searching" in payloads(database, case_id, EventKind.TOOL_RESULT)[-1]["content"]


def test_ask_mode_asks_before_searching(database, make_worker, web):
    worker = make_worker([SEARCH, reply("Found it.")], web_search=web)
    start(database, worker, mode=AgentMode.ASK)
    assert web.questions == []
    answer_draft(database, Decision.APPROVE)
    worker.run_until_idle()
    assert web.questions == [QUESTION]


# ---------- an address from the web ----------


def test_addresses_are_found_however_a_page_writes_them():
    assert addresses_in("Help@acme.example, or refunds [at] acme (dot) example.") == ["help@acme.example", "refunds@acme.example"]


@pytest.mark.parametrize("message, is_from_web", [("Acme charged me twice", True), ("Write to help@acme.example, they charged me twice", False)])
def test_a_draft_says_when_its_address_is_from_the_web(database, make_worker, web, message, is_from_web):
    case_id = start(database, make_worker([SEARCH, SEND], web_search=web), message=message)
    assert [draft["address_from_web"] for draft in payloads(database, case_id, EventKind.APPROVAL_REQUESTED)] == [is_from_web]


@pytest.mark.parametrize("decision, sent", [(Decision.APPROVE, 1), (Decision.REJECT, 0)])
def test_even_full_access_asks_before_writing_to_an_address_from_the_web(database, make_worker, connector, web, decision, sent):
    worker = make_worker([SEARCH, SEND, reply("Okay.")], web_search=web)
    start(database, worker, mode=AgentMode.FULL_ACCESS)
    assert connector.sent == []
    answer_draft(database, decision)
    worker.run_until_idle()
    assert len(connector.sent) == sent


def test_with_two_drafts_to_the_same_web_address_a_no_stays_a_no(database, make_worker, connector, web):
    """Sending the first makes the address a known one. That must not let the rejected one through."""
    both = tool_call("send_email", EMAIL, "send_1")
    both.tool_calls.append(tool_call("send_email", EMAIL | {"subject": "Second"}, "send_2").tool_calls[0])
    worker = make_worker([SEARCH, both, reply("Okay."), reply("Okay.")], web_search=web)
    start(database, worker, mode=AgentMode.FULL_ACCESS)
    for subject, decision in ((EMAIL["subject"], Decision.APPROVE), ("Second", Decision.REJECT)):
        with database.transaction() as session:
            [approval] = [row for row in session.scalars(select(Approval)) if row.action_requests[0]["args"]["subject"] == subject]
            decide(session, approval.id, decision, via=InputSource.TEST, by=DEV_USER_ID)
        worker.run_until_idle()
    assert [email.subject for email in connector.sent] == [EMAIL["subject"]]


def test_full_access_still_writes_to_an_address_the_user_gave(database, make_worker, connector, web):
    start(database, make_worker([SEARCH, SEND, reply("Sent.")], web_search=web), message="Write to help@acme.example", mode=AgentMode.FULL_ACCESS)
    assert len(connector.sent) == 1


# ---------- switching it off ----------


def test_without_the_feature_nothing_is_searched(database, make_worker, web):
    worker = make_worker([SEARCH, reply("Hm.")], web_search=web)
    worker.find_features = lambda user_id: frozenset()
    case_id = start(database, worker)
    assert web.questions == [] and "switched off" in payloads(database, case_id, EventKind.TOOL_RESULT)[0]["content"]


def features_with(*, refresh=lambda: None, flags: dict[str, bool]) -> WorkOSFeatures:
    runtime = SimpleNamespace(refresh=refresh, is_enabled=lambda slug, context, *, default: flags.get(slug, default))
    return WorkOSFeatures(SimpleNamespace(create_feature_flags_runtime_client=lambda: runtime))


def test_a_flag_decides_and_a_missing_one_means_on():
    assert features_with(flags={}).for_person("user_1") == {Feature.WEB_SEARCH}
    assert features_with(flags={"web-search": True}).for_person("user_1") == {Feature.WEB_SEARCH}
    assert features_with(flags={"web-search": False}).for_person("user_1") == frozenset()


def test_when_workos_is_down_the_feature_is_off():
    def fail():
        raise WorkOSError("down")

    assert features_with(refresh=fail, flags={"web-search": True}).for_person("user_1") == frozenset()


def test_it_stops_before_searches_cost_money(monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "x")
    monkeypatch.setattr(web_search_module, "FREE_UNTIL", web_search_module.utc_now().date())
    with pytest.raises(web_search_module.SearchFailed, match="switched off"):
        web_search_module.GatewaySearch().search(QUESTION)
    assert web_search_module.SEARCH_TOOL["config"]["mode"] == "fast"  # the only free one
