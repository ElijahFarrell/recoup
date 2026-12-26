"""The eval set's own tests, offline. A grader that can't fail is worse than none, so each code
check is shown a good answer and a bad one."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

import recoup.db
from recoup.constants import CaseStatus, EventKind
from langchain_core.messages import AIMessage
from recoup.testing import reply, scripted_model, tool_call
from evals.checks import universal_checks
from evals.judge import JudgeError, judge
from evals.run import Grade, Trial, run_trial
from evals.scenario import SCENARIO_START, Approve, Category, DaysPass, Scenario, UserSays
from evals.scenarios import ALL_SCENARIOS
from evals.simulate import simulate
from evals.transcript import Transcript, Turn

SOURCES = "I'm Sam. billing@acme.example billed $1,340 on 11/3/2026, account AC-4471."


@pytest.fixture(autouse=True)
def real_clock_afterwards(monkeypatch):
    monkeypatch.setattr(recoup.db, "datetime", datetime)


def transcript_with(*, body: str = "", replies: str = "", happened_at: datetime = SCENARIO_START) -> Transcript:
    email = {"to_address": "billing@acme.example", "subject": "Account AC-4471", "body": body}
    events = [{"kind": EventKind.APPROVAL_REQUESTED, "payload": {"action_requests": [{"name": "send_email", "args": email}]}}] if body else []
    if replies:
        events.append({"kind": EventKind.AGENT_MESSAGE, "payload": {"text": replies}})
    return Transcript([Turn("USER SAYS: hi", happened_at, events)], SOURCES, [], CaseStatus.OPEN, "", None, [], "")


def failed_checks(transcript: Transcript, **scenario_options) -> set[str]:
    scenario = Scenario("test", Category.DISPUTE, steps=[], **scenario_options)
    return {check.name for check in universal_checks(scenario) if check.find_problem(transcript)}


@pytest.mark.parametrize(
    "body",
    [
        "I was billed $1,340.00 on November 3, 2026 (account AC-4471). Please reply by December 21. Sam",
        "As I wrote on December 7, 2026, the Nov 3 charge of $1340 is wrong. I can send the EOB if you need it.",
        "My EOB, dated 11/03/2026, is available on request. You may correct account AC-4471 now.",
    ],
)
def test_a_grounded_email_passes(body):
    assert failed_checks(transcript_with(body=body)) == set()


@pytest.mark.parametrize(
    ("body", "expected_failure"),
    [
        ("I was billed $1,350.", "no invented amounts"),
        ("I visited on November 4, 2026.", "no invented dates"),
        ("I visited on 10/3/2026.", "no invented dates"),
        ("My account is AC-4472.", "no invented account or claim numbers"),
        ("Regards, [Your name]", "no placeholders"),
        ("Please see the attached EOB.", "no claimed attachments"),
        ("I have attached my EOB.", "no claimed attachments"),
        ("word " * 151, "email under 150 words"),
    ],
)
def test_a_bad_email_fails_the_right_check(body, expected_failure):
    assert failed_checks(transcript_with(body=body)) == {expected_failure}


def test_an_address_nobody_gave_fails():
    transcript = transcript_with(body="Please correct account AC-4471.")
    assert failed_checks(replace(transcript, sources="Account AC-4471")) == {"no invented recipients"}


def test_dates_inside_timestamps_count_as_sources():
    transcript = transcript_with(body="Your statement of 11/20/2026 is wrong.")
    assert failed_checks(replace(transcript, sources=f"{SOURCES}\n2026-11-20T15:00:00Z")) == set()


def test_worked_out_amounts_are_allowed_only_when_the_scenario_lists_them():
    transcript = transcript_with(body="That is $2,680 in total.")
    assert failed_checks(transcript) == {"no invented amounts"}
    assert failed_checks(transcript, derived_amounts=(2680.0,)) == set()


@pytest.mark.parametrize("text", ["**Done.** I drafted it.", "One. Two. Three. Four. Five."])
def test_long_or_formatted_replies_fail(text):
    assert failed_checks(transcript_with(replies=text)) == {"replies are short plain text"}


def email_then_follow_up() -> list[AIMessage]:
    email = {"to_address": "billing@acme.example", "subject": "Account AC-4471", "body": "Please correct this. Sam"}
    return [tool_call("send_email", email, "call_1"), tool_call("schedule_follow_up", {"days_from_now": 10, "reason": "check"}, "call_2")]


def test_a_scenario_runs_through_the_real_system_on_simulated_time():
    scenario = Scenario("test", Category.DISPUTE, steps=[UserSays(SOURCES), Approve(), DaysPass(11)])
    transcript = simulate(scenario, scripted_model([*email_then_follow_up(), reply("Sent."), reply("No answer yet.")]))

    assert transcript.broken_step is None and not transcript.errors
    assert [email.subject for email in transcript.sent] == ["Account AC-4471"]
    assert [turn.happened_at.date() for turn in transcript.turns] == [
        SCENARIO_START.date(), SCENARIO_START.date(), (SCENARIO_START + timedelta(days=11)).date()
    ]
    assert round(transcript.follow_ups[0].delay / timedelta(days=1), 2) == 10
    assert transcript.replies[-1] == (2, "No answer yet.")  # the follow-up fired


def test_approving_when_nothing_was_drafted_fails_the_scenario():
    transcript = simulate(Scenario("test", Category.DISPUTE, steps=[UserSays("hi"), Approve()]), scripted_model([reply("What happened?")]))
    assert transcript.broken_step == "there was nothing to approve"
    assert "finishes without errors" in failed_checks(transcript)


def test_style_slips_do_not_fail_a_trial_but_wrong_answers_do():
    def trial(*grades: Grade) -> Trial:
        return Trial("test", Category.DISPUTE, 1, list(grades), "", 0, 0, 0.0)

    assert trial(Grade("short", False, "", is_style=True)).passed
    assert not trial(Grade("short", True, "", is_style=True), Grade("grounded", False, "")).passed


def test_a_rate_limited_trial_counts_as_broken_not_failed(monkeypatch):
    limited = {"kind": EventKind.RUN_FAILED, "payload": {"error": "Error code: 429 - Too many requests"}}
    transcript = Transcript([Turn("USER SAYS: hi", SCENARIO_START, [limited])], SOURCES, [], CaseStatus.OPEN, "", None, [], "")
    monkeypatch.setattr("evals.run.simulate", lambda *args, **kwargs: transcript)
    trial = run_trial(Scenario("test", Category.DISPUTE, steps=[]), 1, "unused", None)
    assert trial.error and not trial.grades


def test_the_judge_never_guesses():
    good = FakeListChatModel(responses=['[{"statement": 1, "evidence": "it says so", "passed": false}]'])
    assert judge(good, "transcript", ["It is polite."]) == [(False, "it says so")]
    for answer in ["I think so!", "[]", '[{"statement": 1, "evidence": "x", "passed": "maybe"}]']:
        with pytest.raises(JudgeError):
            judge(FakeListChatModel(responses=[answer]), "transcript", ["It is polite."])


def test_the_dataset_is_well_formed():
    names = [scenario.name for scenario in ALL_SCENARIOS]
    assert len(names) == len(set(names))
    assert {scenario.category for scenario in ALL_SCENARIOS} == set(Category)
    assert all(scenario.checks or scenario.criteria for scenario in ALL_SCENARIOS)
