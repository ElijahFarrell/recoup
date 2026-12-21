"""Milestone 6: a replayed step doesn't write its events twice."""

from sqlalchemy import func, select

from recoup.events import append_event
from recoup.models import Event
from recoup.testing import make_case


def test_same_dedupe_key_appends_once(database):
    case_id = make_case(database)
    with database.transaction() as session:
        first = append_event(session, case_id, "tool.result", {"name": "x"}, dedupe_key="tool_result:call_1")
    with database.transaction() as session:
        second = append_event(session, case_id, "tool.result", {"name": "x"}, dedupe_key="tool_result:call_1")

    assert first.seq == second.seq
    with database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(Event).where(Event.kind == "tool.result")) == 1


def test_events_without_a_key_are_never_deduped(database):
    case_id = make_case(database)
    with database.transaction() as session:
        append_event(session, case_id, "note", {})
        append_event(session, case_id, "note", {})
    with database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(Event).where(Event.kind == "note")) == 2
