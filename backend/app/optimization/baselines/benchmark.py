"""Run every algorithm and both engine configs on identical inputs and build the report dict.

Each run is timed around the algorithm call only (median of repeats) and then scored by the same
evaluator against the same Prepared problem. An infeasible run aborts the benchmark: it is a
bug to fix, never a result.
"""

import csv
import statistics
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from app.optimization.baselines.algorithms import run_baseline
from app.optimization.baselines.evaluation import evaluate
from app.optimization.baselines.outcome import ALGORITHM_NAMES
from app.optimization.baselines.report import real_facts, regime_section, run_json
from app.optimization.baselines.report_meta import LIMITATIONS, build_meta
from app.optimization.baselines.run_record import RunRecord
from app.optimization.baselines.synthetic import REGIMES, SCENARIO, Regime, generate_problem
from app.optimization.engine import solve
from app.optimization.loader import DEMAND_CSV, load_problem
from app.optimization.models import PRIORITY_PRESETS, Objective, Problem, Scenario, SolveConfig
from app.optimization.prepare import Prepared, prepare
from app.optimization.results import CURRENT_LABEL, REPLAY_LABEL

T = TypeVar("T")

REPEATS = 5
SEEDS: tuple[int, ...] = tuple(range(1, 21))
RUNTIME_DIGITS = 6
RUNTIME_KEY = "runtime_seconds_median"
# Report keys keep the meaning they had in the stored baseline_results.json, which was produced
# when the engine default was fairness-first: "engine_default" is the "fairness_first" preset and
# "engine_fulfillment_first" is the "fulfillment_first" preset (now the engine default). The orders
# are spelled out through the presets so a later change of the engine default cannot move them.
ENGINE_CONFIGS: dict[str, tuple[Objective, ...]] = {
    "engine_default": PRIORITY_PRESETS["fairness_first"],
    "engine_fulfillment_first": PRIORITY_PRESETS["fulfillment_first"],
}
# The stored report was produced with the old SolveConfig default of 60 deterministic seconds.
# The new default wall limit (10 s per solve) applies on top; the stored runs had no wall limit.
LEGACY_MAX_DETERMINISTIC_TIME = 60.0
REAL_SCENARIOS: tuple[Scenario, ...] = ("current", "historical_replay")
REAL_ORDER_RULE = (
    "demand_requests.csv request_date ascending (date only), ties by request_id; "
    "used by fcfs and purchase_only"
)
SCENARIO_LABELS: dict[str, str] = {"current": CURRENT_LABEL, "historical_replay": REPLAY_LABEL}


class BenchmarkIntegrityError(RuntimeError):
    """An algorithm returned an infeasible allocation."""


@dataclass(frozen=True)
class RealScenarioInput:
    scenario: Scenario
    problem: Problem
    arrival_order: tuple[str, ...]


def real_arrival_order(problem: Problem, demand_csv: Path = DEMAND_CSV) -> tuple[str, ...]:
    """request_date ascending, then request_id, for the problem's requests."""
    with demand_csv.open(newline="", encoding="utf-8") as handle:
        dates = {row["request_id"]: row["request_date"].strip() for row in csv.DictReader(handle)}
    keyed: list[tuple[str, str]] = []
    for request in problem.requests:
        date = dates.get(request.request_id)
        if not date:
            raise ValueError(
                f"request_date missing or blank for request {request.request_id} in {demand_csv}"
            )
        keyed.append((date, request.request_id))
    return tuple(request_id for _, request_id in sorted(keyed))


def load_real_inputs() -> tuple[RealScenarioInput, ...]:
    inputs = []
    for scenario in REAL_SCENARIOS:
        problem = load_problem(scenario)
        inputs.append(RealScenarioInput(scenario, problem, real_arrival_order(problem)))
    return tuple(inputs)


def _timed(call: Callable[[], T], repeats: int) -> tuple[T, float]:
    """First result and the median wall time of `repeats` calls (calls are deterministic)."""
    results: list[T] = []
    seconds: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter()
        results.append(call())
        seconds.append(time.perf_counter() - started)
    return results[0], round(statistics.median(seconds), RUNTIME_DIGITS)


def _checked(record: RunRecord) -> RunRecord:
    if record.evaluation.violations:
        raise BenchmarkIntegrityError(
            f"{record.name} returned an infeasible allocation: "
            f"{list(record.evaluation.violations)[:5]}"
        )
    return record


def _baseline_run(
    name: str,
    problem: Problem,
    scenario: Scenario,
    arrival_order: Sequence[str] | None,
    prep: Prepared,
    repeats: int,
) -> RunRecord:
    outcome, runtime = _timed(lambda: run_baseline(name, problem, scenario, arrival_order), repeats)
    return _checked(
        RunRecord(
            name=name,
            kind="baseline",
            status=outcome.status,
            evaluation=evaluate(prep, outcome.decisions),
            warnings=outcome.warnings,
            runtime_seconds_median=runtime,
        )
    )


def _engine_run(
    name: str,
    priority: tuple[Objective, ...],
    problem: Problem,
    scenario: Scenario,
    prep: Prepared,
    repeats: int,
) -> RunRecord:
    config = SolveConfig(
        scenario=scenario,
        mode="staged",
        priority=priority,
        max_deterministic_time=LEGACY_MAX_DETERMINISTIC_TIME,
    )
    result, runtime = _timed(lambda: solve(problem, config), repeats)
    return _checked(
        RunRecord(
            name=name,
            kind="engine",
            status=result.status,
            evaluation=evaluate(prep, result.decisions),
            warnings=(),
            runtime_seconds_median=runtime,
        )
    )


def run_all(
    problem: Problem,
    scenario: Scenario,
    arrival_order: Sequence[str] | None,
    repeats: int = REPEATS,
) -> dict[str, RunRecord]:
    """The four baselines then both engine configs on the same input, scored identically."""
    prep = prepare(problem, scenario)
    runs = {
        name: _baseline_run(name, problem, scenario, arrival_order, prep, repeats)
        for name in ALGORITHM_NAMES
    }
    for name, priority in ENGINE_CONFIGS.items():
        runs[name] = _engine_run(name, priority, problem, scenario, prep, repeats)
    return runs


def _real_section(item: RealScenarioInput, repeats: int) -> dict[str, object]:
    runs = run_all(item.problem, item.scenario, item.arrival_order, repeats)
    facts = real_facts(
        prepare(item.problem, item.scenario), SCENARIO_LABELS[item.scenario], REAL_ORDER_RULE
    )
    return {**facts, "runs": {name: run_json(record) for name, record in runs.items()}}


def _synthetic_section(
    regimes: Sequence[Regime], seeds: Sequence[int], repeats: int
) -> dict[str, object]:
    sections: dict[str, object] = {}
    for regime in regimes:
        problems = [generate_problem(regime, seed) for seed in seeds]
        instances = [run_all(problem, SCENARIO, None, repeats) for problem in problems]
        sections[regime.name] = regime_section(
            regime, seeds, problems, instances, list(ENGINE_CONFIGS)
        )
    return {"regimes": sections}


def build_report(
    real_inputs: Sequence[RealScenarioInput],
    seeds: Sequence[int] = SEEDS,
    regimes: Sequence[Regime] = REGIMES,
    repeats: int = REPEATS,
) -> dict[str, object]:
    """The whole report as a dict with a fixed key order."""
    return {
        "meta": build_meta(seeds, regimes, repeats, ENGINE_CONFIGS),
        "real_data": {item.scenario: _real_section(item, repeats) for item in real_inputs},
        "synthetic": _synthetic_section(regimes, seeds, repeats),
        "limitations": list(LIMITATIONS),
    }


def strip_runtime(value: object) -> object:
    """Copy of the report without the runtime keys, the only non-deterministic fields."""
    if isinstance(value, dict):
        return {k: strip_runtime(v) for k, v in value.items() if k != RUNTIME_KEY}
    if isinstance(value, list):
        return [strip_runtime(v) for v in value]
    return value
