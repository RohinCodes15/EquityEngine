"""Run one method (or all methods) on one problem and score it with the shared evaluator.

Every method receives the SAME Problem and scenario. The digest of what each method actually
received is computed from the arguments of its call (prepare(problem, scenario); the engine's
scenario is taken from its SolveConfig). Metrics come only from baselines.evaluation.evaluate,
never from an algorithm's own numbers. A violation is recorded, never raised: the run then has
no metrics and becomes a failure case.

Timing wraps the algorithm call only (median of N repeats). Decisions are deterministic, so the
repeats also double as a determinism check (repeats_identical).
"""

import hashlib
import statistics
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TypeVar

from app.optimization.baselines.algorithms import run_baseline
from app.optimization.baselines.evaluation import evaluate
from app.optimization.baselines.metrics import Metrics, Number
from app.optimization.engine import solve
from app.optimization.models import Problem, Scenario
from app.optimization.prepare import Prepared, prepare
from app.optimization.results import Decision, Result
from app.optimization.sweeps.costs import CostBlock, cost_block
from app.optimization.sweeps.digest import prepared_digest, problem_digest
from app.optimization.sweeps.grids import MAX_DETERMINISTIC_TIME, PAIRED_METRICS
from app.optimization.sweeps.methods import MethodSpec

T = TypeVar("T")
RUNTIME_DIGITS = 6
LIMIT_STATUSES = frozenset({"FEASIBLE", "UNKNOWN"})
PLAN_STATUSES = frozenset({"COMPLETED", "OPTIMAL", "FEASIBLE", "BUDGET_NOT_EVALUABLE"})
WEIGHTED_NOTE_PREFIXES = ("Weights imply", "Cost dominates", "Weighted cost term omitted")


@dataclass(frozen=True)
class StageInfo:
    name: str
    status: str
    deterministic_time: float


@dataclass(frozen=True)
class Raw:
    """What one call of an algorithm returned, reduced to the fields the benchmark needs."""

    status: str
    decisions: tuple[Decision, ...]
    received_scenario: Scenario
    stages: tuple[StageInfo, ...] = ()
    unmet_causes: tuple[tuple[str, int], ...] = ()
    infeasibility_constraints: tuple[str, ...] = ()
    weighted_notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class MethodRun:
    name: str
    kind: str
    status: str
    received_digest: str
    decisions_sha256: str
    repeats_identical: bool | None
    violations: tuple[str, ...]
    budget_check: str
    metrics: Metrics | None
    costs: CostBlock | None
    raw: Raw
    runtime_seconds_median: float

    @property
    def limit_hit(self) -> bool | None:
        """Engine only: a stage ended FEASIBLE/UNKNOWN or used the whole deterministic time."""
        if self.kind != "engine":
            return None
        return any(
            s.status in LIMIT_STATUSES or s.deterministic_time >= MAX_DETERMINISTIC_TIME
            for s in self.raw.stages
            if s.status != "SKIPPED"
        )

    def values(self) -> dict[str, Number]:
        """Every paired metric (None where the run has no metrics or the value is unknown)."""
        out: dict[str, Number] = {name: None for name in PAIRED_METRICS}
        if self.metrics is None:
            return out
        for name in PAIRED_METRICS:
            if hasattr(self.metrics, name):
                out[name] = getattr(self.metrics, name)
        if self.costs is not None:
            out["total_cost_cents"] = self.costs.total_cost_cents
            out["savings_vs_all_purchase_cents"] = self.costs.savings_vs_all_purchase_cents
        return out


@dataclass(frozen=True)
class InstanceRun:
    scenario: Scenario
    instance_digest: str
    runs: dict[str, MethodRun]


@dataclass(frozen=True)
class Timing:
    baseline_repeats: int
    engine_repeats: int


def decisions_digest(decisions: Sequence[Decision]) -> str:
    text = "|".join(d.model_dump_json() for d in decisions)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _timed(call: Callable[[], T], repeats: int) -> tuple[list[T], float]:
    results: list[T] = []
    seconds: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter()
        results.append(call())
        seconds.append(time.perf_counter() - started)
    return results, round(statistics.median(seconds), RUNTIME_DIGITS)


def _engine_raw(result: Result, scenario: Scenario) -> Raw:
    causes = Counter(u.cause for u in result.unmet)
    core = result.infeasibility_core
    return Raw(
        status=result.status,
        decisions=result.decisions,
        received_scenario=scenario,
        stages=tuple(StageInfo(s.name, s.status, s.deterministic_time) for s in result.stages),
        unmet_causes=tuple(sorted(causes.items())),
        infeasibility_constraints=() if core is None else core.constraints,
        weighted_notes=tuple(w for w in result.warnings if w.startswith(WEIGHTED_NOTE_PREFIXES)),
    )


def _invoke(
    spec: MethodSpec, problem: Problem, scenario: Scenario, arrival_order: Sequence[str] | None
) -> Raw:
    if spec.kind == "baseline":
        outcome = run_baseline(spec.name, problem, scenario, arrival_order)
        return Raw(outcome.status, outcome.decisions, scenario)
    config = spec.config(scenario)
    return _engine_raw(solve(problem, config), config.scenario)


def received_scenario(spec: MethodSpec, scenario: Scenario) -> Scenario:
    """The scenario the method's call carries (the engine's lives in its SolveConfig)."""
    return spec.config(scenario).scenario if spec.kind == "engine" else scenario


def _score(
    prep: Prepared, raw: Raw
) -> tuple[tuple[str, ...], str, Metrics | None, CostBlock | None]:
    evaluation = evaluate(prep, raw.decisions)
    metrics = evaluation.metrics if raw.status in PLAN_STATUSES else None
    costs = None if metrics is None else cost_block(prep, raw.decisions, metrics)
    return evaluation.violations, evaluation.budgets, metrics, costs


def run_method(
    spec: MethodSpec,
    problem: Problem,
    scenario: Scenario,
    arrival_order: Sequence[str] | None,
    prep: Prepared,
    repeats: int,
) -> MethodRun:
    """Time the call, digest what it received, then score its decisions with the evaluator."""
    received = problem_digest(problem, received_scenario(spec, scenario))
    raws, runtime = _timed(lambda: _invoke(spec, problem, scenario, arrival_order), repeats)
    raw = raws[0]
    digests = {decisions_digest(r.decisions) for r in raws}
    violations, budget_check, metrics, costs = _score(prep, raw)
    return MethodRun(
        name=spec.name,
        kind=spec.kind,
        status=raw.status,
        received_digest=received,
        decisions_sha256=decisions_digest(raw.decisions),
        repeats_identical=None if repeats == 1 else len(digests) == 1,
        violations=violations,
        budget_check=budget_check,
        metrics=metrics,
        costs=costs,
        raw=raw,
        runtime_seconds_median=runtime,
    )


def run_instance(
    problem: Problem,
    scenario: Scenario,
    specs: Sequence[MethodSpec],
    arrival_order: Sequence[str] | None,
    timing: Timing,
) -> InstanceRun:
    """Every spec on the identical problem and scenario, scored by the same evaluator."""
    prep = prepare(problem, scenario)
    runs: dict[str, MethodRun] = {}
    for spec in specs:
        repeats = timing.baseline_repeats if spec.kind == "baseline" else timing.engine_repeats
        runs[spec.name] = run_method(spec, problem, scenario, arrival_order, prep, repeats)
    return InstanceRun(scenario, prepared_digest(prep), runs)
