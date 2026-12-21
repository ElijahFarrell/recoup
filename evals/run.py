"""Runs scenarios several times each, grades them, and compares the result with an earlier run."""

import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.language_models import BaseChatModel

from recoup.orchestrator import Orchestrator

from .checks import universal_checks
from .judge import JudgeError, judge
from .scenario import Scenario
from .simulate import simulate

JUDGE_ATTEMPTS = 2

# The model provider refused or dropped the call: rate limits, outages, timeouts.
PROVIDER_FAILURE = re.compile(r"Error code: (?:429|5\d\d)|Connection error|timed out", re.I)


class ProviderUnavailable(RuntimeError):
    """The model never got to answer, so the trial says nothing about the agent."""


@dataclass(frozen=True)
class Grade:
    name: str
    passed: bool
    detail: str
    judged: bool = False
    is_style: bool = False


@dataclass(frozen=True)
class Trial:
    scenario: str
    category: str
    number: int
    grades: list[Grade]
    transcript: str
    input_tokens: int
    output_tokens: int
    # How long the agent took over the whole scenario, without the judge.
    seconds: float
    # Set when the harness or the judge broke. Such a trial says nothing about the agent.
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and all(grade.passed or grade.is_style for grade in self.grades)


def run_trial(scenario: Scenario, number: int, agent_model: str | BaseChatModel, judge_model: BaseChatModel | None) -> Trial:
    usage = UsageMetadataCallbackHandler()
    grades: list[Grade] = []
    seconds = 0.0
    transcript_text, error = "", None
    try:
        started_at = time.monotonic()
        transcript = simulate(scenario, agent_model, Orchestrator(agent_model), callbacks=[usage])
        seconds = time.monotonic() - started_at
        transcript_text = transcript.render()
        if refused := next((problem for problem in transcript.errors if PROVIDER_FAILURE.search(problem)), None):
            raise ProviderUnavailable(refused)
        for check in [*universal_checks(scenario), *scenario.checks]:
            problem = check.find_problem(transcript)
            grades.append(Grade(check.name, problem is None, problem or "", is_style=check.is_style))
        if judge_model and scenario.criteria:
            verdicts = _judge_with_retry(judge_model, transcript_text, scenario.criteria)
            grades += [Grade(name, passed, evidence, judged=True) for name, (passed, evidence) in zip(scenario.criteria, verdicts, strict=True)]
    except Exception as problem:  # one broken trial shouldn't lose the others
        error = f"{type(problem).__name__}: {problem}"
    return Trial(
        scenario.name, scenario.category, number, grades, transcript_text,
        input_tokens=sum(used["input_tokens"] for used in usage.usage_metadata.values()),
        output_tokens=sum(used["output_tokens"] for used in usage.usage_metadata.values()),
        seconds=seconds,
        error=error,
    )


def _judge_with_retry(judge_model: BaseChatModel, transcript_text: str, criteria: list[str]) -> list[tuple[bool, str]]:
    for attempt in range(1, JUDGE_ATTEMPTS + 1):
        try:
            return judge(judge_model, transcript_text, criteria)
        except JudgeError:
            if attempt == JUDGE_ATTEMPTS:
                raise
    raise AssertionError("unreachable")


def run_all(
    scenarios: list[Scenario], trials: int, agent_model: str | BaseChatModel, judge_model: BaseChatModel | None, concurrency: int
) -> list[Trial]:
    with ThreadPoolExecutor(concurrency) as pool:
        pending = [
            pool.submit(run_trial, scenario, number, agent_model, judge_model)
            for scenario in scenarios
            for number in range(1, trials + 1)
        ]
        return [future.result() for future in pending]


# ---------- reporting ----------


def save(trials: list[Trial], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(trial) | {"passed": trial.passed} for trial in trials], indent=1, ensure_ascii=False))


def pass_rates(trials: list[dict]) -> dict[str, tuple[int, int]]:
    """scenario → (trials passed, trials that counted). Broken trials don't count."""
    rates: dict[str, tuple[int, int]] = {}
    for trial in trials:
        passed, counted = rates.get(trial["scenario"], (0, 0))
        rates[trial["scenario"]] = (passed + trial["passed"], counted + (trial["error"] is None))
    return rates


def report(trials: list[Trial], baseline: list[dict] | None) -> str:
    records = [asdict(trial) | {"passed": trial.passed} for trial in trials]
    rates, baseline_rates = pass_rates(records), pass_rates(baseline or [])
    failures: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for trial in trials:
        if trial.error:
            failures[trial.scenario]["(trial broke, not counted)"].append(trial.error)
        for grade in trial.grades:
            if not grade.passed:
                failures[trial.scenario][f"(style) {grade.name}" if grade.is_style else grade.name].append(grade.detail)

    lines = []
    category = None
    for trial in trials:
        if trial.number != 1:
            continue
        if trial.category != category:
            category = trial.category
            lines.append(f"\n{category}")
        passed, counted = rates[trial.scenario]
        before = baseline_rates.get(trial.scenario)
        verdict = "SKIP" if not counted else "ok  " if passed == counted else "FAIL"
        change = f"   was {before[0]}/{before[1]}" if before and before != (passed, counted) else ""
        lines.append(f"  {verdict} {passed}/{counted}  {trial.scenario}{change}")
        for name, details in failures[trial.scenario].items():
            lines.append(f"         {len(details)}x {name}: {details[0][:220]}")

    total_passed, total_counted = (sum(numbers) for numbers in zip(*rates.values(), strict=True))
    tidy = sum(trial.passed and all(grade.passed for grade in trial.grades) for trial in trials)
    lines.append(f"\n{total_passed}/{total_counted} trials handled the case right ({tidy} with no style slips), {len(trials) - total_counted} broke")
    lines.append(f"agent tokens: {sum(t.input_tokens for t in trials):,} in, {sum(t.output_tokens for t in trials):,} out")
    lines.append(f"median time per scenario: {median(trial.seconds for trial in trials):.1f}s")
    return "\n".join(lines)
