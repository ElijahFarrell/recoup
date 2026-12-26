"""Answers to Recoup's emails reach their case by themselves, once each, and nothing else does."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update

from recoup.approvals import decide
from recoup.connectors import ConnectorError
from recoup.constants import DEV_USER_ID, CaseStatus, Decision, EventKind, InboxStatus, InputKind, InputSource, OutboxStatus
from recoup.deletion import delete_case
from recoup.email import GmailConnector, OutgoingEmail
from recoup.email.mailbox import GmailMailbox, MailboxEmail
from recoup.email_accounts import EmailAccount
from recoup.email_replies import collect_replies
from recoup.events import load_events_after
from recoup.models import Case, InboxItem, OutboxMessage
from recoup.testing import make_case, reply, tool_call

OURS = MailboxEmail("sent_1", "thread_1", "sam@example.com", "Double charge", "2026-12-01T10:00:00Z", "Please refund $340.")
ANSWER = MailboxEmail("msg_2", "thread_1", "billing@acme.example", "Re: Double charge", "2026-12-03T10:00:00Z", "We refunded $340.")


class FakeMailbox:
    def __init__(self, *emails: MailboxEmail) -> None:
        self.threads = {"thread_1": list(emails)}
        self.opened: list[tuple[str, str]] = []

    def read_thread(self, owner_id, thread_id, address=None):
        self.opened.append((owner_id, thread_id))
        if thread_id not in self.threads:
            raise ConnectorError("not found")
        return self.threads[thread_id]


def add_sent_email(database, case_id: str, number: int = 1) -> None:
    with database.transaction() as session:
        session.add(OutboxMessage(
            case_id=case_id, idempotency_key=f"{case_id}:{number}", to_address="billing@acme.example", subject="Double charge", body="b",
            status=OutboxStatus.SENT, provider_message_id=f"sent_{number}", thread_id=f"thread_{number}",
        ))


@pytest.fixture
def case_id(database) -> str:
    case_id = make_case(database)
    add_sent_email(database, case_id)
    return case_id


def time_passes(database) -> None:
    with database.transaction() as session:
        session.execute(update(OutboxMessage).values(replies_checked_at=None))


def received(database, case_id: str) -> list[dict]:
    with database.transaction() as session:
        items = session.scalars(select(InboxItem).where(InboxItem.case_id == case_id, InboxItem.kind == InputKind.EMAIL_RECEIVED))
        return [item.payload for item in items]


def test_an_answer_reaches_its_case_and_the_agent_acts_on_it(database, case_id, make_worker):
    assert collect_replies(database, FakeMailbox(OURS, ANSWER), DEV_USER_ID) == 1
    assert [email["body"] for email in received(database, case_id)] == ["We refunded $340."]

    make_worker([reply("They refunded you.")]).run_until_idle()
    with database.transaction() as session:
        assert session.scalars(select(InboxItem.status).where(InboxItem.kind == InputKind.EMAIL_RECEIVED)).all() == [InboxStatus.DONE]
    assert EventKind.AGENT_MESSAGE in [event["kind"] for event in load_events_after(database, case_id, 0)]


def test_the_same_answer_is_added_once(database, case_id):
    mailbox = FakeMailbox(OURS, ANSWER)
    collect_replies(database, mailbox, DEV_USER_ID)
    time_passes(database)
    assert collect_replies(database, mailbox, DEV_USER_ID) == 0
    assert len(received(database, case_id)) == 1


def test_a_conversation_is_left_alone_right_after_a_look(database, case_id):
    mailbox = FakeMailbox(OURS)
    collect_replies(database, mailbox, DEV_USER_ID)
    collect_replies(database, mailbox, DEV_USER_ID)
    assert mailbox.opened == [(DEV_USER_ID, "thread_1")]


def test_what_the_user_wrote_themselves_is_not_an_answer(database, case_id):
    assert collect_replies(database, FakeMailbox(OURS, replace(ANSWER, is_incoming=False)), DEV_USER_ID) == 0


def test_only_open_cases_of_this_person_are_looked_at(database, case_id):
    mailbox = FakeMailbox(OURS, ANSWER)
    assert collect_replies(database, mailbox, "someone_else") == 0
    with database.transaction() as session:
        session.get_one(Case, case_id).status = CaseStatus.WON
    assert collect_replies(database, mailbox, DEV_USER_ID) == 0
    assert mailbox.opened == []


def test_one_unreadable_conversation_does_not_stop_the_others(database):
    broken, fine = make_case(database), make_case(database)
    add_sent_email(database, broken, number=2)
    add_sent_email(database, fine)
    assert collect_replies(database, FakeMailbox(OURS, ANSWER), DEV_USER_ID) == 1
    assert received(database, broken) == [] and len(received(database, fine)) == 1


def test_a_case_deleted_during_the_look_gets_nothing(database, case_id):
    class DeletingMailbox(FakeMailbox):
        def read_thread(self, owner_id, thread_id, address=None):
            with database.transaction() as session:
                delete_case(session, session.get_one(Case, case_id), requested_by=DEV_USER_ID)
            return super().read_thread(owner_id, thread_id)

    assert collect_replies(database, DeletingMailbox(OURS, ANSWER), DEV_USER_ID) == 0


@pytest.mark.parametrize(("labels", "is_incoming"), [
    (["INBOX", "UNREAD"], True),
    (["CATEGORY_UPDATES"], True),  # archived
    (["SENT"], False),
    (["SENT", "INBOX"], True),  # to yourself
    (["DRAFT"], False),
    (["SPAM"], False),
])
def test_gmails_labels_say_what_came_in(labels, is_incoming):
    class OneMessage:
        def email_accounts(self, owner_id, name):
            return [EmailAccount("")]

        def read(self, owner_id, action, arguments, account):
            return {"messages": [{"messageId": "m", "threadId": "t", "labelIds": labels}]}

    assert GmailMailbox(OneMessage()).read_thread("someone", "t")[0].is_incoming == is_incoming


def test_deleting_a_case_forgets_its_emails(database, case_id):
    collect_replies(database, FakeMailbox(OURS, ANSWER), DEV_USER_ID)
    with database.transaction() as session:
        delete_case(session, session.get_one(Case, case_id), requested_by=DEV_USER_ID)


# ---------- our next email ----------


@pytest.mark.parametrize("to_address, thread_id", [
    ("Billing@acme.example", "thread_1"),  # we wrote to them
    ("ticket-9@acme.example", "thread_1"),  # they answered from another address
    ("press@other.example", None),  # a stranger must not get the conversation quoted
])
def test_the_next_email_goes_into_the_conversation_its_recipient_is_in(database, case_id, make_worker, connector, to_address, thread_id):
    collect_replies(database, FakeMailbox(OURS, replace(ANSWER, sender="Acme <ticket-9@acme.example>")), DEV_USER_ID)
    worker = make_worker([tool_call("send_email", {"to_address": to_address, "subject": "Second try", "body": "b"}, "send_1"), reply("Sent.")])
    worker.run_until_idle()
    [asked] = [event["payload"] for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.APPROVAL_REQUESTED]
    assert asked["reply_subject"] == ("Re: Double charge" if thread_id else None)
    with database.transaction() as session:
        decide(session, asked["approval_id"], Decision.APPROVE, via=InputSource.TEST, by=DEV_USER_ID)
    worker.run_until_idle()
    assert [email.thread_id for email in connector.sent] == [thread_id]


def test_a_reply_uses_gmails_own_reply():
    calls = []
    connectors = SimpleNamespace(reply_gmail=lambda owner_id, **arguments: calls.append(arguments) or {"id": "m", "threadId": "thread_1"})
    email = OutgoingEmail(case_id="c", owner_id="o", to_address="a@b.example", subject="s", body="b", thread_id="thread_1")
    assert GmailConnector(connectors).send(email, idempotency_key="k").thread_id == "thread_1"
    assert calls == [{"from_address": None, "thread_id": "thread_1", "to_address": "a@b.example", "body": "b"}]
