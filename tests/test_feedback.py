"""People rate what the agent said. Whoever runs Recoup sees the case only if it was shared."""

from dataclasses import replace

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from recoup import api
from recoup.config import get_settings
from recoup.constants import DEV_USER_ID, EventKind
from recoup.events import load_events_after
from recoup.people import add_person
from recoup.slack import SlackApp, tell_about_feedback
from recoup.slack.client import Installation, SlackError
from recoup.slack.links import connect
from recoup.testing import reply, tool_call

READER_EMAIL = "runs-recoup@test"
STATUS = {"status": "waiting", "summary": "Secret clinic", "needed_from_user": "", "amount_at_stake": None}


@pytest.fixture
def client(database, monkeypatch) -> TestClient:
    monkeypatch.setattr(api, "get_settings", lambda: replace(get_settings(), feedback_reader_email=READER_EMAIL))
    return TestClient(api.create_app(database))


@pytest.fixture
def become_reader(database):
    def become() -> None:
        with database.transaction() as session:
            add_person(session, user_id=DEV_USER_ID, email=READER_EMAIL, name="Alex")

    return become


@pytest.fixture
def rated(database, client, make_worker) -> tuple[str, int]:
    """A case whose agent said two things. Returns the url for rating the first, and its seq."""
    file_id = client.post("/files", params={"name": "scan.txt"}, content=b"secret scan").json()["id"]
    case_id = client.post("/cases", json={"title": "Secret clinic", "details": "charged twice", "file_ids": [file_id]}).json()["id"]
    worker = make_worker([tool_call("update_case_status", STATUS, "c1"), reply("First"), reply("Second")])
    worker.run_until_idle()
    client.post(f"/cases/{case_id}/inputs", json={"text": "and a later secret"})
    worker.run_until_idle()
    seq = next(event["seq"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.AGENT_MESSAGE)
    return f"/cases/{case_id}/feedback/{seq}", seq


def test_without_sharing_only_the_note_and_the_tool_names_are_seen(client, rated, become_reader):
    url, seq = rated
    assert client.put(url, json={"rating": "down", "note": " wrong date "}).json() == {
        "event_seq": seq, "rating": "down", "note": "wrong date", "share_case": False,
    }
    become_reader()
    [listed] = client.get("/reports").json()
    report = client.get(f"/reports/{listed['id']}").json()
    assert (report["note"], report["tools"], report["person"], report["events"]) == ("wrong date", ["update_case_status"], "Alex", None)
    assert "ecret" not in str(report)


def test_sharing_copies_the_case_up_to_that_message_without_files(client, rated, become_reader):
    url, seq = rated
    client.put(url, json={"rating": "down", "share_case": True})
    become_reader()
    events = client.get(f"/reports/{client.get('/reports').json()[0]['id']}").json()["events"]
    assert events[-1]["seq"] == seq and events[-1]["payload"]["text"] == "First"
    assert "charged twice\n[Attached, not shared: scan.txt]" in [event["payload"].get("text") for event in events]
    assert "later secret" not in str(events) and "file_" not in str(events)


def test_changing_your_mind_removes_the_copy_and_taking_it_back_removes_it_all(client, rated, become_reader):
    url, _ = rated
    client.put(url, json={"rating": "down", "share_case": True})
    client.put(url, json={"rating": "up"})
    become_reader()
    [report] = client.get("/reports").json()
    assert (report["rating"], report["is_shared"]) == ("up", False)
    client.delete(url)
    assert client.get("/reports").json() == []


def test_only_the_reader_sees_reports(client, rated):
    client.put(rated[0], json={"rating": "down"})
    assert client.get("/reports").status_code == 404
    assert client.get("/reports/fb_x").status_code == 404


def test_only_messages_from_the_agent_can_be_rated(client, rated):
    case_url = rated[0].rsplit("/", 1)[0]
    assert client.put(f"{case_url}/1", json={"rating": "down"}).status_code == 404
    assert client.put(f"{case_url}/9999", json={"rating": "down"}).status_code == 404


def test_feedback_goes_with_its_case(client, rated, become_reader):
    url, _ = rated
    client.put(url, json={"rating": "down", "share_case": True})
    assert client.delete(url.split("/feedback")[0]).status_code == 204
    become_reader()
    assert client.get("/reports").json() == []


def test_a_thumbs_down_is_told_once_in_slack_without_what_was_written(database, client, rated, become_reader, monkeypatch):
    slack = SlackApp(client_id="i", client_secret="s", signing_secret="s", encryption_key=Fernet.generate_key().decode(), web_url="https://recoup.test")
    posted, is_down = [], [True]

    def post(token, channel, message):
        if is_down.pop() if is_down else False:
            raise SlackError("no")
        posted.append(message)

    monkeypatch.setattr(slack, "post", post)

    def tell() -> int:
        return tell_about_feedback(database, slack, READER_EMAIL, "https://recoup.test")

    with database.transaction() as session:
        connect(session, slack, DEV_USER_ID, Installation("T", "U", "D", "token"))
    client.put(rated[0], json={"rating": "down", "note": "it named my secret clinic"})
    assert tell() == 0  # connected, but not the one who runs Recoup
    become_reader()
    assert [tell(), tell(), tell()] == [0, 1, 0]
    assert posted[0].text == "1 new thumbs down. Kind of case: general."
    assert "ecret" not in str(posted[0])
