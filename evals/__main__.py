"""uv run python -m evals: plays the scenarios with the real model and prints a report."""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from recoup.agent.model import resolve_model
from recoup.config import DEFAULT_MODEL, PROJECT_ROOT, get_settings

from .calibration import calibrate
from .run import report, run_all, save
from .scenario import Category
from .scenarios import ALL_SCENARIOS

RESULTS_DIR = PROJECT_ROOT / "data" / "evals"


def main(
    only: Annotated[list[str] | None, typer.Option(help="Scenario names to run. Repeatable.")] = None,
    category: Annotated[Category | None, typer.Option(help="Run one category.")] = None,
    trials: Annotated[int, typer.Option(min=1, help="Runs per scenario. The model varies, so one run proves little.")] = 3,
    model: Annotated[str | None, typer.Option(help="Agent model. Defaults to MODEL.")] = None,
    judge_model: Annotated[str, typer.Option(help="Model that grades the judgment calls.")] = DEFAULT_MODEL,
    judge: Annotated[bool, typer.Option(help="--no-judge runs only the code checks.")] = True,
    baseline: Annotated[Path | None, typer.Option(help="Earlier results file to compare with.")] = None,
    concurrency: Annotated[int, typer.Option(min=1)] = 8,
    check_judge: Annotated[bool, typer.Option(help="Only test the judge against the hand-labelled examples.")] = False,
) -> None:
    settings = get_settings()
    logging.getLogger("recoup.worker").setLevel(logging.CRITICAL)  # failed runs are in the report
    grader = resolve_model(judge_model)
    if check_judge:
        typer.echo(calibrate(grader))
        return

    unknown = set(only or []) - {scenario.name for scenario in ALL_SCENARIOS}
    if unknown:
        raise typer.BadParameter(f"no such scenario: {', '.join(sorted(unknown))}")
    scenarios = [s for s in ALL_SCENARIOS if (not only or s.name in only) and (not category or s.category == category)]
    results = run_all(scenarios, trials, resolve_model(model or settings.model), grader if judge else None, concurrency)
    path = RESULTS_DIR / f"{datetime.now():%Y-%m-%d-%H%M%S}.json"
    save(results, path)
    typer.echo(report(results, json.loads(baseline.read_text()) if baseline else None))
    typer.echo(f"saved to {path}")


typer.run(main)
