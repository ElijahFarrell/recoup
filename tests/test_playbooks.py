"""You can rewrite a playbook, reset it, and a case keeps the version it started with."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from recoup.api import create_app
from recoup.constants import DEV_USER_ID, PLAYBOOK_FOR_CASE_TYPE, CaseType
from recoup.models import EditedPlaybook
from recoup.people import add_person, personal_workspace_id
from recoup.playbooks import default_playbooks, playbooks_of, save_playbook
from recoup.testing import make_case, reply, say, tool_call

OWN_TEXT = "## 1. My way\n- Always mention that I've been a customer for ten years."


@pytest.fixture
def client(database):
    return TestClient(create_app(database))


def general(client) -> dict:
    return next(playbook for playbook in client.get("/playbooks").json() if playbook["case_type"] == CaseType.GENERAL)


def pinned_playbooks(worker, case_id) -> list[str]:
    messages = worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"]
    return [message.content for message in messages if message.additional_kwargs.get("skill")]


def test_our_playbooks_are_read_whole(client):
    playbooks = {playbook["case_type"]: playbook for playbook in client.get("/playbooks").json()}
    assert list(playbooks) == list(PLAYBOOK_FOR_CASE_TYPE)
    subscription = playbooks["subscription"]
    assert subscription["title"] == "Forgotten or unwanted subscription"
    assert subscription["description"].startswith("A subscription, free trial")
    assert subscription["instructions"].startswith("## 1. Get the facts straight")
    assert "Mark the case won only when" in subscription["instructions"]


def test_edit_then_reset(client):
    default = general(client)
    assert client.put("/playbooks/general", json={"instructions": OWN_TEXT}).json()["is_edited"]
    client.put("/playbooks/general", json={"instructions": OWN_TEXT + " Twice."})
    assert general(client) == {**default, "instructions": OWN_TEXT + " Twice.", "is_edited": True}
    assert client.delete("/playbooks/general").json() == general(client) == default


@pytest.mark.parametrize(("case_type", "instructions"), [("unsorted", "x"), ("nonsense", "x"), ("general", ""), ("general", "x" * 20_001)])
def test_what_cannot_be_saved(client, case_type, instructions):
    assert client.put(f"/playbooks/{case_type}", json={"instructions": instructions}).status_code == 422


def test_a_new_case_follows_the_edited_playbook_and_a_running_one_does_not(client, database, make_worker):
    worker = make_worker([reply("a"), reply("b"), tool_call("read_file", {"file_path": "/playbooks/general-refund/SKILL.md"}, "c1"), reply("c")])
    old_case = make_case(database, first_message="They owe me $50")
    worker.run_until_idle()
    client.put("/playbooks/general", json={"instructions": OWN_TEXT})

    new_case = make_case(database, first_message="They owe me $60")
    worker.run_until_idle()
    say(database, old_case, "any news?")
    worker.run_until_idle()

    [old_text], [new_text] = pinned_playbooks(worker, old_case), pinned_playbooks(worker, new_case)
    assert "ten years" in new_text and "ten years" not in old_text
    # Looking it up again later finds the text the case started with, too.
    read_again = worker.graph.get_state({"configurable": {"thread_id": old_case}}).values["messages"][-2]
    assert "Get the facts straight" in read_again.content and "ten years" not in read_again.content


def test_you_hear_when_our_version_changed_after_you_edited(client, database):
    client.put("/playbooks/general", json={"instructions": OWN_TEXT})
    with database.transaction() as session:
        session.execute(update(EditedPlaybook).values(default_version="an older text of ours"))
    assert general(client)["has_newer_default"]
    client.put("/playbooks/general", json={"instructions": OWN_TEXT})  # saving again means you've seen it
    assert not general(client)["has_newer_default"]


def test_your_edits_are_yours_alone(database):
    with database.transaction() as session:
        add_person(session, user_id="user_blair", email="", name="")
        save_playbook(session, personal_workspace_id("user_blair"), CaseType.GENERAL, OWN_TEXT)
        assert playbooks_of(session, personal_workspace_id(DEV_USER_ID)) == list(default_playbooks().values())
