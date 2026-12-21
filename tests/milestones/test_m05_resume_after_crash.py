"""Milestone 5: after a crash mid-run, resume the run from its checkpoint; don't re-send the input."""

from langchain_core.messages import HumanMessage

from recoup.models import InboxItem
from recoup.testing import CRASH, make_case, reply, tool_call


def skip_retry_backoff(database) -> None:
    with database.transaction() as session:
        for item in session.query(InboxItem).all():
            item.not_before = None


def test_crashed_run_resumes_without_duplicating_the_input(database, make_worker):
    worker = make_worker([
        tool_call("get_case_overview", {}, "call_overview_1"),  # checkpointed before the crash
        CRASH,                                                    # the worker "dies" on the next model call
        reply("Picked up where I left off."),
    ])
    case_id = make_case(database, first_message="Please look into the Acme bill.")

    worker.run_once()  # crashes
    skip_retry_backoff(database)  # the failed attempt waits 30s before a retry (M10)
    worker.run_once()  # retries

    state = worker.graph.get_state({"configurable": {"thread_id": case_id}})
    user_turns = [message for message in state.values["messages"] if isinstance(message, HumanMessage) and "skill" not in message.additional_kwargs]
    assert len(user_turns) == 1, "the input must reach the agent exactly once"
    assert state.values["messages"][-1].content == "Picked up where I left off."
    with database.transaction() as session:
        assert session.query(InboxItem).one().status == "done"
