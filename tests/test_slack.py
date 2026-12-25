"""Recoup in Slack: what it says there and when, and that what people write or press lands on the right case."""

import json
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from slack_sdk.errors import SlackApiError
from sqlalchemy import select

from recoup.api import create_app
from recoup.constants import DEV_USER_ID, ApprovalStatus, CaseStatus, InputSource
from recoup.files import MAX_FILE_BYTES
from recoup.models import Approval, Case, InboxItem, SlackLink, SlackThread
from recoup.people import add_person
from recoup.slack import SlackApp
from recoup.slack.client import Installation
from recoup.slack.incoming import plain_text
from recoup.slack.links import connect, disconnect
from recoup.testing import make_case, reply, say, tool_call

TEAM, SLACK_USER, CHANNEL = "T1", "U1", "D1"
EMAIL = {"to_address": "billing@acme.example", "subject": "Double charge", "body": "Please refund <b>$340</b>. *Sam*"}
SEND = tool_call("send_email", EMAIL, "c1")


class FakeSlack:
    """Stands in for Slack's WebClient. Remembers what was posted, by ts."""

    def __init__(self):
        self.posts, self.reactions, self.errors, self.uninstalled = {}, [], [], 0

    def _maybe_fail(self):
        if self.errors:
            raise SlackApiError("no", {"error": self.errors.pop(0)})

    def chat_postMessage(self, **message):
        self._maybe_fail()
        ts = f"{len(self.posts) + 1}.0"
        self.posts[ts] = message
        return {"ts": ts}

    def chat_update(self, *, ts, **message):
        self.posts[ts] |= message

    def reactions_add(self, **reaction):
        self.reactions.append(reaction["timestamp"])

    def oauth_v2_access(self, **_):
        return {"access_token": "xoxb-secret", "team": {"id": TEAM}, "authed_user": {"id": SLACK_USER}}

    def conversations_open(self, **_):
        return {"channel": {"id": CHANNEL}}

    def apps_uninstall(self, **_):
        self.uninstalled += 1


@pytest.fixture
def fake():
    return FakeSlack()


@pytest.fixture
def slack(fake):
    return SlackApp(
        client_id="id", client_secret="secret", signing_secret="signing", encryption_key=Fernet.generate_key().decode(),
        web_url="https://recoup.test", make_client=lambda token=None: fake,
    )


@pytest.fixture
def client(database, slack):
    return TestClient(create_app(database, slack=slack), follow_redirects=False)


@pytest.fixture
def linked(database, slack):
    with database.transaction() as session:
        connect(session, slack, DEV_USER_ID, Installation(TEAM, SLACK_USER, CHANNEL, "xoxb-secret"))


@pytest.fixture
def run(make_worker, slack):
    """run(script) → a worker replaying it, after it did everything there was to do."""

    def factory(script):
        worker = make_worker(script)
        worker.slack = slack
        worker.run_until_idle()
        return worker

    return factory


def signed(client, slack, path, body: str):
    timestamp = str(int(time.time()))
    headers = {"X-Slack-Request-Timestamp": timestamp, "X-Slack-Signature": slack.verifier.generate_signature(timestamp=timestamp, body=body)}
    return client.post(path, content=body, headers=headers)


@pytest.fixture
def write(client, slack):
    def send(text, *, ts="100.1", thread_ts=None, event_id=None, user=SLACK_USER, **extra):
        event = {"type": "message", "channel_type": "im", "channel": CHANNEL, "user": user, "text": text, "ts": ts, **extra}
        if thread_ts:
            event["thread_ts"] = thread_ts
        body = json.dumps({"type": "event_callback", "event_id": event_id or f"Ev{ts}", "team_id": TEAM, "event": event})
        response = signed(client, slack, "/slack/events", body)
        assert response.status_code == 200, response.text

    return send


@pytest.fixture
def press(client, slack):
    def send(button, *, user=SLACK_USER):
        payload = {"user": {"id": user, "team_id": TEAM}, "actions": [{"action_id": button["action_id"], "value": button["value"]}]}
        assert signed(client, slack, "/slack/actions", urlencode({"payload": json.dumps(payload)})).status_code == 200

    return send


def buttons(post) -> dict[str, dict]:
    return {button["text"]["text"]: button for block in post["blocks"] if block["type"] == "actions" for button in block["elements"]}


def all_cases(database):
    with database.transaction() as session:
        return session.scalars(select(Case).order_by(Case.created_at)).all()


# ---------- a whole case ----------


def test_a_message_opens_a_case_and_a_button_sends_its_email(database, linked, write, press, run, fake, connector):
    write("Acme charged me <https://acme.example|acme.example> twice &amp; won't answer")
    assert fake.reactions == ["100.1"]
    worker = run([SEND, reply("Sent. I'll check back in a week.")])

    (question,) = fake.posts.values()
    assert question["channel"] == CHANNEL and question["thread_ts"] == "100.1" and not question["reply_broadcast"]
    assert EMAIL["body"] in json.dumps(question["blocks"])
    assert list(buttons(question)) == ["Send it", "Don't send", "Open in Recoup"]
    assert connector.sent == []

    press(buttons(question)["Send it"])
    worker.run_until_idle()
    assert len(connector.sent) == 1
    assert buttons(question) == {} and "You approved this." in json.dumps(question["blocks"])
    assert fake.posts["2.0"]["text"] == "Sent. I'll check back in a week."

    press({"action_id": "reject", "value": json.dumps({"case_id": all_cases(database)[0].id, "ask_id": "apr_gone"})})  # too late, and harmless
    with database.transaction() as session:
        approval = session.scalars(select(Approval)).one()
        assert (approval.status, approval.decided_via, approval.decided_by) == (ApprovalStatus.APPROVED, InputSource.SLACK, DEV_USER_ID)
        assert session.scalars(select(InboxItem).order_by(InboxItem.id)).first().payload["text"] == "Acme charged me acme.example twice & won't answer"


def test_a_reply_in_the_thread_changes_the_draft(database, linked, write, run, fake, connector):
    write("Acme charged me twice")
    worker = run([SEND, tool_call("send_email", EMAIL | {"body": "I called on Monday."}, "c2"), reply("Done.")])
    write("mention I called on Monday", ts="100.2", thread_ts="100.1")
    worker.run_until_idle()
    assert "Dropped" in json.dumps(fake.posts["1.0"]["blocks"]) and buttons(fake.posts["1.0"]) == {}
    write("send it", ts="100.3", thread_ts="100.1")
    worker.run_until_idle()
    assert [email.body for email in connector.sent] == ["I called on Monday."]
    assert len(all_cases(database)) == 1


def test_a_step_can_be_ticked_off(linked, write, press, run, fake):
    write("Cancel my gym")
    step = {"title": "Cancel at the desk", "instructions": "Show them this.", "url": "https://gym.example/cancel", "text_to_paste": "I cancel today."}
    worker = run([tool_call("ask_user_to_do", step, "s1"), reply("Your turn."), reply("Great.")])
    assert list(buttons(fake.posts["1.0"])) == ["Open the page", "Done", "I got stuck"]
    press(buttons(fake.posts["1.0"])["Done"])
    worker.run_until_idle()
    assert "You did this." in json.dumps(fake.posts["1.0"]["blocks"])
    assert fake.posts["2.0"]["text"] == "Great."


# ---------- when it speaks up ----------


def test_a_case_from_the_web_only_speaks_up_when_it_needs_you_or_ends(database, linked, run, fake):
    case_id = make_case(database, title="Harbor Hotel", first_message="hi")
    worker = run([
        reply("Looking into it."),
        SEND,
        tool_call("update_case_status", {"status": CaseStatus.WON, "summary": "Refunded."}, "c3"), reply("They paid you back $240."),
    ])
    assert fake.posts == {}
    say(database, case_id, "go on")
    worker.run_until_idle()
    assert fake.posts["1.0"]["blocks"][0]["text"]["text"] == "Harbor Hotel" and fake.posts["1.0"]["thread_ts"] is None
    say(database, case_id, "they paid")
    worker.run_until_idle()
    assert "Harbor Hotel" in json.dumps(fake.posts["1.0"]["blocks"])  # still there without its buttons
    assert (fake.posts["2.0"]["text"], fake.posts["2.0"]["thread_ts"], fake.posts["2.0"]["reply_broadcast"]) == ("They paid you back $240.", "1.0", True)


def test_connecting_does_not_tell_old_stories(database, slack, run, fake):
    make_case(database, first_message="hi")
    run([SEND])
    with database.transaction() as session:
        connect(session, slack, DEV_USER_ID, Installation(TEAM, SLACK_USER, CHANNEL, "t"))
    run([])
    assert fake.posts == {}


def test_a_draft_too_long_to_show_cannot_be_approved_unseen(linked, write, run, fake):
    write("Acme charged me twice")
    run([tool_call("send_email", EMAIL | {"body": "long " * 1000}, "c1")])
    assert list(buttons(fake.posts["1.0"])) == ["Open in Recoup"]


def test_a_message_waits_while_slack_is_down_and_is_skipped_when_refused(database, linked, write, run, fake):
    write("Acme charged me twice")
    fake.errors = ["service_unavailable"]
    worker = run([reply("First."), reply("Second.")])
    assert fake.posts == {}
    worker.run_until_idle()
    assert [post["text"] for post in fake.posts.values()] == ["First."]
    fake.errors = ["invalid_blocks"]
    write("and?", ts="100.2", thread_ts="100.1")
    worker.run_until_idle()
    worker.run_until_idle()
    assert len(fake.posts) == 1


@pytest.mark.parametrize("how", ["posting", "event"])
def test_removing_the_app_in_slack_disconnects(how, database, linked, write, run, fake, client, slack):
    write("Acme charged me twice")
    if how == "posting":
        fake.errors = ["account_inactive"]
        run([reply("Hello.")])
    else:
        signed(client, slack, "/slack/events", json.dumps({"type": "event_callback", "team_id": TEAM, "event": {"type": "app_uninstalled"}}))
    assert client.get("/slack").json() == {"available": True, "connected": False}
    assert len(all_cases(database)) == 1


# ---------- what comes in ----------


def test_slack_sending_an_event_twice_opens_one_case(database, linked, write):
    write("Acme charged me twice")
    write("Acme charged me twice")
    assert len(all_cases(database)) == 1


@pytest.mark.parametrize("extra", [{"bot_id": "B1"}, {"subtype": "message_changed"}, {"subtype": "message_deleted"}])
def test_our_own_messages_and_edits_are_ignored(database, linked, write, extra):
    write("hello", **extra)
    assert all_cases(database) == []


def test_send_it_outside_a_thread_opens_nothing_and_asks_which(database, linked, write, fake):
    write("send it")
    assert all_cases(database) == []
    assert "which one" in fake.posts["1.0"]["text"]


def test_an_attached_bill_reaches_the_case(database, linked, write, slack, monkeypatch):
    monkeypatch.setattr(slack, "download", lambda token, file: b"cleaning $186")
    write("what is this", subtype="file_share", files=[{"name": "bill.txt"}])
    with database.transaction() as session:
        assert session.scalars(select(InboxItem)).one().payload["files"][0]["name"] == "bill.txt"


def test_files_only_come_from_slack_and_not_too_big(linked, write, fake, database):
    write("see file", files=[{"name": "a", "url_private": "https://evil.example/a"}])
    write("see file", ts="100.2", files=[{"name": "a", "url_private": "https://files.slack.com/a", "size": MAX_FILE_BYTES + 1}])
    assert "can't open" in fake.posts["1.0"]["text"] and "4 MB" in fake.posts["2.0"]["text"]
    assert all_cases(database) == []


def test_a_colleague_without_an_account_is_told_to_connect(database, linked, write, press, run, fake):
    write("hi", user="U2")
    assert "/settings/general" in fake.posts["1.0"]["text"]
    write("Acme charged me twice", ts="100.2")
    run([SEND])
    press(buttons(fake.posts["2.0"])["Send it"], user="U2")
    with database.transaction() as session:
        assert session.scalars(select(Approval)).one().status == ApprovalStatus.PENDING


def test_nobody_reaches_someone_elses_case(database, slack, linked, write, press, run, fake):
    with database.transaction() as session:
        add_person(session, user_id="user_blair", email="b@test", name="Blair")
        connect(session, slack, "user_blair", Installation(TEAM, "U2", "D2", "t"))
    write("Acme charged me twice")
    run([SEND])
    write("send it", ts="100.5", thread_ts="100.1", user="U2")
    press(buttons(fake.posts["1.0"])["Send it"], user="U2")
    with database.transaction() as session:
        assert session.scalars(select(Approval)).one().status == ApprovalStatus.PENDING
        assert len(session.scalars(select(InboxItem)).all()) == 1


@pytest.mark.parametrize("path", ["/slack/events", "/slack/actions"])
def test_a_request_without_slacks_signature_is_refused(client, path):
    assert client.post(path, content=json.dumps({"type": "event_callback"})).status_code == 403


def test_slacks_first_question_is_answered_before_there_are_keys(database):
    answer = TestClient(create_app(database)).post("/slack/events", json={"type": "url_verification", "challenge": "abc"})
    assert answer.json() == {"challenge": "abc"}


@pytest.mark.parametrize(("sent", "typed"), [
    ("<mailto:a@b.example|a@b.example>", "a@b.example"), ("<https://a.example/x?y=1>", "https://a.example/x?y=1"), ("1 &lt; 2 &amp; 3", "1 < 2 & 3"),
])
def test_slacks_markup_is_undone(sent, typed):
    assert plain_text(sent) == typed


# ---------- connecting ----------


def test_connecting_and_disconnecting(database, client, slack, fake):
    url = client.post("/slack/connect").json()["sign_in_url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    assert client.get("/slack/callback", params={"code": "c", "state": state}).headers["location"].endswith("/settings/general")
    assert client.get("/slack").json() == {"available": True, "connected": True}
    assert "connected" in fake.posts["1.0"]["text"]
    with database.transaction() as session:
        assert "xoxb-secret" not in session.get_one(SlackLink, DEV_USER_ID).sealed_token
    client.delete("/slack")
    assert client.get("/slack").json()["connected"] is False and fake.uninstalled == 1


@pytest.mark.parametrize("starter", [None, "user_mallory"])
def test_an_answer_to_someone_elses_connecting_is_refused(client, slack, starter):
    state = parse_qs(urlsplit(slack.connect_url(starter)).query)["state"][0] if starter else "made-up"
    client.get("/slack/callback", params={"code": "c", "state": state})
    assert client.get("/slack").json()["connected"] is False


def test_the_app_stays_while_a_colleague_uses_it(database, slack, linked, fake):
    with database.transaction() as session:
        connect(session, slack, "user_blair", Installation(TEAM, "U2", "D2", "t"))
    disconnect(database, slack, DEV_USER_ID)
    assert fake.uninstalled == 0


def test_a_deleted_case_leaves_its_thread_with_an_answer(database, client, linked, write, fake):
    write("Acme charged me twice")
    client.delete(f"/cases/{all_cases(database)[0].id}")
    write("hello?", ts="100.2", thread_ts="100.1")
    assert "can't find the case" in fake.posts["1.0"]["text"]
    with database.transaction() as session:
        assert session.scalars(select(SlackThread)).all() == []
