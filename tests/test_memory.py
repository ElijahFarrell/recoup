"""What Recoup remembers: only what you wrote is saved without asking, and nothing old is used unchecked."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy import select

from recoup.api import create_app
from recoup.approvals import decide
from recoup.constants import DEV_USER_ID, ApprovalStatus, Decision, EventKind, FactSource, InputKind, InputSource
from recoup.email_scan import decide_finding
from recoup.events import load_events_after
from recoup.inbox import enqueue_input
from recoup.memory import facts_for_agent, remember_from_case, specifics_of
from recoup.models import Approval, Finding, OutboxMessage, RememberedFact
from recoup.testing import ScriptedChatModel, make_case, reply, say, tool_call

INSURER = "Your insurer is BlueCross."
SAID = "My insurer is BlueCross now, and they won't pay"
LONG_AGO = timedelta(days=91)


@pytest.fixture
def client(database):
    return TestClient(create_app(database))


def remember(call_id="r1", fact=INSURER, quote=SAID, can_change=True, replaces=""):
    return tool_call("remember_fact", {"fact": fact, "can_change": can_change, "user_quote": quote, "replaces_fact_id": replaces}, call_id)


def email(call_id="e1", body="My insurer is BlueCross. Please bill them."):
    return tool_call("send_email", {"to_address": "billing@acme.example", "subject": "My bill", "body": body}, call_id)


def add(client, text=INSURER, can_change=True) -> str:
    return client.post("/memory", json={"text": text, "can_change": can_change}).json()["id"]


def facts(client) -> list[dict]:
    return client.get("/memory").json()


def make_stale(database, fact_id):
    with database.transaction() as session:
        session.get_one(RememberedFact, fact_id).confirmed_at -= LONG_AGO


def tool_results(database, case_id) -> list[str]:
    return [event["payload"]["content"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.TOOL_RESULT]


def told_to_agent(database, case_id) -> str:
    with database.transaction() as session:
        return facts_for_agent(session, case_id)


# ---------- what may be saved ----------


def test_what_you_wrote_is_saved_and_your_other_cases_know_it(client, database, make_worker):
    worker = make_worker([remember(), reply("ok")])
    case_id = make_case(database, first_message=f"{SAID}.")
    worker.run_until_idle()
    [fact] = facts(client)
    assert (fact["source"], fact["case_id"], fact["quote"]) == (FactSource.SAID_IN_CASE, case_id, SAID)
    assert INSURER in told_to_agent(database, make_case(database))


@pytest.mark.parametrize(
    ("fact", "quote"),
    [
        (INSURER, ""),  # says itself it's from somewhere else
        (INSURER, "I'm with BlueCross"),  # words the user never wrote
        ("Your insurer is Aetna.", SAID),  # a real quote, about something else
        ("Your BlueCross member number is 8841.", SAID),  # adds a number
        ("You always accept the first offer.", SAID),  # has nothing to do with the quote
    ],
)
def test_what_you_did_not_write_waits_for_your_yes(client, database, make_worker, fact, quote):
    worker = make_worker([remember(fact=fact, quote=quote), reply("ok")])
    case_id = make_case(database, first_message=SAID)
    worker.run_until_idle()
    [proposal] = facts(client)
    assert proposal["source"] == FactSource.OUTSIDE and proposal["confirmed_at"] is None
    assert told_to_agent(database, case_id) == ""

    assert client.post(f"/memory/{proposal['id']}/confirm").json()["confirmed_at"]
    assert fact in told_to_agent(database, case_id)


def test_an_email_is_not_you(client, database, make_worker):
    worker = make_worker([reply("hi"), remember(), reply("ok")])
    case_id = make_case(database, first_message="help")
    with database.transaction() as session:
        enqueue_input(session, case_id, InputKind.EMAIL_RECEIVED, {"from_address": "a@b.example", "body": SAID}, source=InputSource.EMAIL)
    worker.run_until_idle()
    assert facts(client)[0]["confirmed_at"] is None


def test_a_case_opened_from_the_email_scan_starts_with_words_that_are_not_yours(client, database, make_worker):
    with database.transaction() as session:
        finding = Finding(
            owner_id=DEV_USER_ID, merchant_key="m", merchant="M", case_type="general", title="A bill", reason=SAID,
            message_id="1", thread_id="1", received_at="now",
        )
        session.add(finding)
        session.flush()
        decide_finding(session, finding, "open", source=InputSource.WEB, author_id=DEV_USER_ID)
    make_worker([remember(), reply("ok")]).run_until_idle()
    assert facts(client)[0]["confirmed_at"] is None


@pytest.mark.parametrize("text", ["Your card is 4242 4242 4242 4242.", "Your SSN is 123-45-6789.", "Your password is hunter2.", " ", "x" * 201])
def test_what_is_never_kept(client, database, make_worker, text):
    make_case(database, first_message=text)
    assert client.post("/memory", json={"text": text, "can_change": False}).status_code in (409, 422)
    make_worker([remember(fact=text, quote=text), reply("ok")]).run_until_idle()
    assert facts(client) == []


def test_a_quote_with_a_secret_in_it_is_not_kept(client, database, make_worker):
    text = "My insurer is BlueCross and my password is hunter2"
    make_case(database, first_message=text)
    make_worker([remember(quote=text), reply("ok")]).run_until_idle()
    assert facts(client) == []


def test_a_replayed_step_saves_once_and_the_same_fact_is_not_saved_twice(client, database, make_worker):
    case_id = make_case(database, first_message=SAID)
    for _ in range(2):
        with database.transaction() as session:
            remember_from_case(session, case_id, INSURER, can_change=True, quote=SAID, replaces_id=None, idempotency_key="k")
    make_worker([remember(fact="your insurer is bluecross."), reply("ok")]).run_until_idle()
    assert len(facts(client)) == 1
    assert "already remembered" in tool_results(database, case_id)[0]


# ---------- changing ----------


def test_a_new_fact_ends_the_old_one_which_older_bills_still_need(client, database, make_worker):
    old_id = add(client)
    case_id = make_case(database, first_message="I moved to Aetna in June")
    make_worker([remember(fact="Your insurer is Aetna.", quote="I moved to Aetna", replaces=old_id), reply("ok")]).run_until_idle()
    old, new = facts(client)
    assert old["ended_at"] and not new["ended_at"]
    current, ended = told_to_agent(database, case_id).split("No longer true")
    assert "Aetna" in current and "BlueCross" not in current and "BlueCross. (until about" in ended


def test_a_change_read_somewhere_else_leaves_the_old_fact_alone_until_you_agree(client, database, make_worker):
    old_id = add(client)
    case_id = make_case(database, first_message="see my email")
    make_worker([remember(fact="Your insurer is Aetna.", quote="", replaces=old_id), reply("ok")]).run_until_idle()
    assert "Aetna" not in told_to_agent(database, case_id) and INSURER in told_to_agent(database, case_id)
    client.post(f"/memory/{facts(client)[1]['id']}/confirm")
    assert facts(client)[0]["ended_at"]


def test_editing_and_forgetting(client, database):
    case_id = make_case(database)
    fact_id = add(client, "You sign as Sam.", can_change=False)
    same = client.put(f"/memory/{fact_id}", json={"text": "You sign as Sam.", "can_change": False}).json()
    assert same["id"] == fact_id
    new = client.put(f"/memory/{fact_id}", json={"text": "You sign as Sam Rivera.", "can_change": False}).json()
    assert client.put(f"/memory/{fact_id}", json={"text": "Again.", "can_change": False}).status_code == 409
    # It couldn't change, so the old wording was simply wrong. The agent isn't told about it.
    assert "until about" not in told_to_agent(database, case_id)
    assert client.delete(f"/memory/{fact_id}").status_code == 204
    assert [fact["id"] for fact in facts(client)] == [new["id"]]
    client.delete(f"/memory/{new['id']}")
    assert told_to_agent(database, case_id) == ""


# ---------- going stale ----------


def test_an_old_fact_cannot_go_in_an_email_until_you_confirm_it(client, database, make_worker):
    fact_id = add(client)
    make_stale(database, fact_id)
    case_id = make_case(database, first_message="They billed me instead of my insurer")
    assert "ask before using it" in told_to_agent(database, case_id)
    worker = make_worker([
        email(), tool_call("confirm_fact", {"fact_id": fact_id, "user_quote": "yes"}, "c1"), reply("Still with BlueCross?"),
        tool_call("confirm_fact", {"fact_id": fact_id, "user_quote": "yes, still"}, "c2"), email("e2"),
    ])
    worker.run_until_idle()
    refused, not_confirmed = tool_results(database, case_id)
    assert fact_id in refused and "didn't write that" in not_confirmed
    with database.transaction() as session:
        assert session.scalars(select(Approval)).all() == []

    say(database, case_id, "Yes, still!")
    worker.run_until_idle()
    with database.transaction() as session:
        assert session.scalars(select(Approval)).one().status == ApprovalStatus.PENDING
    assert not facts(client)[0]["needs_confirming"]


def test_confirming_a_fact_next_to_the_email_does_not_skip_your_approval(client, database, make_worker):
    """Found by the evals: the email had a problem when the approval was decided, and none when it was sent."""
    fact_id = add(client)
    make_stale(database, fact_id)
    make_case(database, first_message="Still the same insurer. They overcharged me")
    both = AIMessage(content="", tool_calls=[
        *tool_call("confirm_fact", {"fact_id": fact_id, "user_quote": "Still the same insurer"}, "c1").tool_calls, *email().tool_calls,
    ])
    make_worker([both, email("e2")]).run_until_idle()
    with database.transaction() as session:
        assert session.scalars(select(OutboxMessage)).all() == []
        assert session.scalars(select(Approval)).one().status == ApprovalStatus.PENDING


@pytest.mark.parametrize(
    ("can_change", "message", "body"),
    [
        (False, "They overcharged me", "I'm with BlueCross."),  # can't go stale
        (True, "BlueCross says you should refund me", "I'm with BlueCross."),  # said it here
        (True, "They overcharged me", "Please refund me."),  # isn't used
    ],
)
def test_when_an_old_fact_is_no_reason_to_ask(client, database, make_worker, can_change, message, body):
    make_stale(database, add(client, can_change=can_change))
    make_case(database, first_message=message)
    make_worker([email(body=body)]).run_until_idle()
    with database.transaction() as session:
        assert session.scalars(select(Approval)).one()


def test_a_fact_that_goes_stale_while_a_draft_waits_does_not_undo_your_answer(client, database, make_worker):
    fact_id = add(client)
    make_case(database, first_message="They overcharged me")
    worker = make_worker([email(), reply("sent")])
    worker.run_until_idle()
    make_stale(database, fact_id)
    with database.transaction() as session:
        decide(session, session.scalars(select(Approval)).one().id, Decision.APPROVE, via=InputSource.TEST, by=DEV_USER_ID)
    worker.run_until_idle()
    with database.transaction() as session:
        assert session.scalars(select(OutboxMessage)).one()


def test_a_draft_says_which_words_came_from_memory(client, database, make_worker):
    fact_id = add(client)
    add(client, "Your Lakeside Dental account is 20817.", can_change=False)
    case_id = make_case(database, first_message="Another dentist, Harbor Dental, overcharged me")
    make_worker([email(body="I'm with BlueCross. Harbor Dental charged me twice.")]).run_until_idle()
    [asked] = [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.APPROVAL_REQUESTED]
    assert asked["from_memory"] == [{"fact_id": fact_id, "words": ["bluecross"]}]


def test_the_model_reads_memory_fresh_on_every_call(client, database, make_worker, monkeypatch):
    seen: list[str] = []
    generate = ScriptedChatModel._generate
    monkeypatch.setattr(ScriptedChatModel, "_generate", lambda self, messages, **kwargs: seen.append(str(messages[0].content)) or generate(self, messages, **kwargs))
    fact_id = add(client)
    case_id = make_case(database, first_message="hello")
    worker = make_worker([reply("a"), reply("b")])
    worker.run_until_idle()
    client.delete(f"/memory/{fact_id}")
    say(database, case_id, "and now?")
    worker.run_until_idle()
    assert INSURER in seen[0] and INSURER not in seen[1]


def test_which_words_are_specific():
    assert specifics_of("Your member ID at Blue-Cross is XK-8841, email sam@x.example.") == {"blue-cross", "xk-8841", "sam@x.example"}
    assert specifics_of("You like short, follow-up emails.") == set()
