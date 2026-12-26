"""New cases get sorted, get the right playbook, and big messages become several cases."""

from sqlalchemy import select

from recoup.constants import DEV_USER_ID, CaseType, EventKind, FindingDecision, FindingStatus, InputSource
from recoup.email.mailbox import MailboxEmail, SearchResult
from recoup.email_scan import decide_finding, new_findings, scan_mailbox
from recoup.events import load_events_after
from recoup.models import Case, Finding
from recoup.orchestrator import Problem, SpottedCharge
from recoup.testing import make_case, reply, say


class FakeOrchestrator:
    def __init__(self, problems=(), charges=(), crashes=0) -> None:
        self.problems, self.charges, self.crashes = list(problems), list(charges), crashes

    def sort_problem(self, text, file_blocks, meter):
        if self.crashes:
            self.crashes -= 1
            raise RuntimeError("model unavailable")
        return self.problems

    def spot_charges(self, emails, meter):
        return self.charges


STARZ = Problem(title="Starz renewal, $74.99", case_type=CaseType.SUBSCRIPTION)
ACME = Problem(title="Acme Health double bill", case_type=CaseType.MEDICAL_BILL)


def conversation(worker, case_id) -> list:
    return worker.graph.get_state({"configurable": {"thread_id": case_id}}).values["messages"]


def test_a_new_case_is_sorted_and_gets_its_playbook_once(database, make_worker):
    worker = make_worker([reply("On it."), reply("Still on it.")], orchestrator=FakeOrchestrator([STARZ]))
    case_id = make_case(database, title="starz charged me", first_message="starz charged me $74.99")
    worker.run_until_idle()
    say(database, case_id, "any news?")
    worker.run_until_idle()

    with database.transaction() as session:
        case = session.get_one(Case, case_id)
        assert (case.agent_type, case.title) == (CaseType.SUBSCRIPTION, STARZ.title)
    playbooks = [message for message in conversation(worker, case_id) if message.additional_kwargs.get("skill")]
    assert [message.additional_kwargs["skill"]["name"] for message in playbooks] == ["forgotten-subscription"]
    assert "Forgot to cancel" in playbooks[0].content


def test_two_problems_become_two_cases(database, make_worker):
    worker = make_worker([reply("a"), reply("b")], orchestrator=FakeOrchestrator([STARZ, ACME]))
    case_id = make_case(database, first_message="Starz charged me, and Acme billed me twice")
    worker.run_until_idle()

    with database.transaction() as session:
        cases = {case.title: case for case in session.scalars(select(Case))}
    assert {title: case.agent_type for title, case in cases.items()} == {STARZ.title: "subscription", ACME.title: "medical_bill"}
    for title, case in cases.items():
        first_input = conversation(worker, case.id)[0].content
        assert "Acme billed me twice" in first_input and f"only about: {title}" in first_input
    sorted_event = next(event for event in load_events_after(database, case_id, 0) if event["kind"] == EventKind.CASE_SORTED)
    assert [other["title"] for other in sorted_event["payload"]["other_cases"]] == [ACME.title]


def test_a_failed_sort_is_retried_not_lost(database, make_worker):
    worker = make_worker([reply("ok")], orchestrator=FakeOrchestrator([STARZ], crashes=1))
    case_id = make_case(database, first_message="starz")
    worker.run_until_idle()

    with database.transaction() as session:
        assert session.get_one(Case, case_id).agent_type == CaseType.UNSORTED
    assert load_events_after(database, case_id, 0)[-1]["kind"] == EventKind.RUN_FAILED


# ---------- the email scan ----------

RECEIPT = MailboxEmail("m1", "t1", "no-reply@starz.example", "Your receipt", "2026-12-20T08:00:00Z", "Renewed for $74.99")
CHARGE = SpottedCharge(message_id="m1", merchant="Starz", title=STARZ.title, case_type=CaseType.SUBSCRIPTION, reason="It renewed for a year.")


class OneReceipt:
    def search(self, owner_id, query, limit):
        return SearchResult([RECEIPT])


def scan(database) -> int:
    return scan_mailbox(database, OneReceipt(), FakeOrchestrator(charges=[CHARGE]), DEV_USER_ID)


def test_the_scan_asks_once_and_opens_nothing(database):
    assert (scan(database), scan(database)) == (1, 0)
    with database.transaction() as session:
        assert session.scalars(select(Case)).all() == []
        [finding] = new_findings(session, DEV_USER_ID)
        decide_finding(session, finding, FindingDecision.DISMISS, source=InputSource.WEB, author_id=DEV_USER_ID)
    assert scan(database) == 0


def test_yes_opens_a_case_that_skips_sorting(database, make_worker):
    scan(database)
    with database.transaction() as session:
        [finding] = new_findings(session, DEV_USER_ID)
        case_id = decide_finding(session, finding, FindingDecision.OPEN, source=InputSource.WEB, author_id=DEV_USER_ID).case_id
    worker = make_worker([reply("Looking.")])
    worker.run_until_idle()

    with database.transaction() as session:
        assert session.get_one(Case, case_id).agent_type == CaseType.SUBSCRIPTION
        assert session.scalars(select(Finding.status)).one() == FindingStatus.OPENED
    assert "Gmail thread t1" in conversation(worker, case_id)[0].content
