"""The agent's reply is visible while it's being written, and gone once it's logged."""

from recoup import live_reply
from recoup.constants import EventKind
from recoup.events import load_events_after
from recoup.live_reply import load_live_reply
from recoup.testing import AIMessage, make_case, reply


def record_live_texts(monkeypatch, database, case_id: str) -> list[str]:
    """Write on every token, and note what a reader would see after each one."""
    monkeypatch.setattr(live_reply, "WRITE_INTERVAL_SECONDS", 0)
    seen: list[str] = []
    original_add = live_reply.LiveReplyWriter.add

    def add_and_read(self, message, metadata):
        original_add(self, message, metadata)
        if current := load_live_reply(database, case_id):
            seen.append(current["payload"]["text"])

    monkeypatch.setattr(live_reply.LiveReplyWriter, "add", add_and_read)
    return seen


def logged_messages(database, case_id: str) -> list[str]:
    return [event["payload"]["text"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.AGENT_MESSAGE]


def test_reply_grows_then_moves_to_the_log(database, make_worker, monkeypatch):
    case_id = make_case(database, first_message="hello")
    seen = record_live_texts(monkeypatch, database, case_id)
    make_worker([reply("I sent it")]).run_until_idle()

    assert list(dict.fromkeys(seen)) == ["I ", "I sent ", "I sent it"]
    assert load_live_reply(database, case_id) is None
    assert logged_messages(database, case_id) == ["I sent it"]


def test_subagent_words_are_not_shown(database, make_worker, monkeypatch):
    case_id = make_case(database, first_message="audit this")
    seen = record_live_texts(monkeypatch, database, case_id)
    delegate = AIMessage(
        content="", tool_calls=[{"name": "task", "args": {"description": "audit", "subagent_type": "bill-auditor"}, "id": "call_1"}]
    )
    make_worker([delegate, reply("internal arithmetic"), reply("You were overcharged")]).run_until_idle()

    assert "You were overcharged" in seen
    assert not any("internal" in text for text in seen)


def test_a_failed_run_leaves_no_half_reply(database, make_worker, monkeypatch):
    case_id = make_case(database, first_message="hello")
    record_live_texts(monkeypatch, database, case_id)
    monkeypatch.setattr("recoup.runner._message_events", lambda message: 1 / 0)
    make_worker([reply("I sent it")]).run_once()

    assert load_live_reply(database, case_id) is None
