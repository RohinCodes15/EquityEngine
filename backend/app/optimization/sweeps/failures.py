"""Failure-case detection, declared before any run.

Rules (each instance and method is checked against all of them):
- violations: the shared evaluator found any feasibility violation (always a bug).
- constraints_not_identical: a method's received digest differs from the instance digest.
- status_not_as_expected: baseline status != COMPLETED or engine status != OPTIMAL, unless the
  case declares another expected status (floor too high -> INFEASIBLE; all-unknown costs with a
  budget -> BUDGET_NOT_EVALUABLE).
- engine_not_optimal: any engine status other than OPTIMAL is LISTED; `expected` is true only
  when the case declared exactly that status.
- decisions_not_repeatable: repeated calls returned different decisions.
- engine_fewer_units_than_baseline / engine_cost_per_unit_above_cost_first: quality findings
  (a weakness, not a bug).
- runtime_threshold_exceeded: an engine call took longer than ENGINE_RUNTIME_THRESHOLD_SECONDS.
  Runtime-derived, so it is kept apart (key prefix "runtime") from the deterministic cases.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Literal

from app.optimization.sweeps.grids import ENGINE_RUNTIME_THRESHOLD_SECONDS, WORST_CASES_SHOWN
from app.optimization.sweeps.methods import BASELINE_NAMES, COST_FIRST_NAME
from app.optimization.sweeps.runner import InstanceRun, MethodRun
from app.optimization.sweeps.stats import number

Category = Literal["integrity", "status", "quality"]
DEFAULT_BASELINE_STATUS = "COMPLETED"
DEFAULT_ENGINE_STATUS = "OPTIMAL"
RULES_QUALITY = ("engine_fewer_units_than_baseline", "engine_cost_per_unit_above_cost_first")


@dataclass(frozen=True)
class FailureCase:
    scope: str
    point: str
    seed: int | None
    method: str
    rule: str
    category: Category
    expected: bool
    gap: int | float | None
    detail: dict[str, object] = field(default_factory=dict)

    def to_json(self) -> dict[str, object]:
        return {
            "scope": self.scope,
            "point": self.point,
            "seed": self.seed,
            "method": self.method,
            "rule": self.rule,
            "category": self.category,
            "expected": self.expected,
            "gap": self.gap,
            "detail": self.detail,
        }

    def sort_key(self) -> tuple[object, ...]:
        gap = -(self.gap or 0)
        return (gap, self.scope, self.point, -1 if self.seed is None else self.seed, self.method)


@dataclass(frozen=True)
class Context:
    scope: str
    point: str
    seed: int | None
    quality_engines: Sequence[str]
    expected_status: Mapping[str, str] = field(default_factory=dict)


def _case(
    ctx: Context, method: str, rule: str, category: Category, **fields: object
) -> FailureCase:
    expected = bool(fields.pop("expected", False))
    gap = fields.pop("gap", None)
    return FailureCase(
        ctx.scope,
        ctx.point,
        ctx.seed,
        method,
        rule,
        category,
        expected,
        gap if isinstance(gap, int | float) else None,
        dict(fields),
    )


def declared_status(ctx: Context, run: MethodRun) -> str:
    default = DEFAULT_BASELINE_STATUS if run.kind == "baseline" else DEFAULT_ENGINE_STATUS
    return ctx.expected_status.get(run.name, default)


def _integrity_and_status(ctx: Context, instance: InstanceRun) -> list[FailureCase]:
    found: list[FailureCase] = []
    for run in instance.runs.values():
        if run.violations:
            found.append(
                _case(
                    ctx,
                    run.name,
                    "violations",
                    "integrity",
                    gap=len(run.violations),
                    count=len(run.violations),
                    first=list(run.violations[:3]),
                )
            )
        if run.received_digest != instance.instance_digest:
            found.append(_case(ctx, run.name, "constraints_not_identical", "integrity"))
        if run.repeats_identical is False:
            found.append(_case(ctx, run.name, "decisions_not_repeatable", "integrity"))
        declared = declared_status(ctx, run)
        if run.status != declared:
            found.append(
                _case(
                    ctx,
                    run.name,
                    "status_not_as_expected",
                    "status",
                    status=run.status,
                    declared=declared,
                )
            )
        if run.kind == "engine" and run.status != DEFAULT_ENGINE_STATUS:
            found.append(
                _case(
                    ctx,
                    run.name,
                    "engine_not_optimal",
                    "status",
                    expected=run.status == declared,
                    status=run.status,
                    stage_statuses=[s.status for s in run.raw.stages],
                    limit_hit=run.limit_hit,
                )
            )
    return found


def _units(run: MethodRun) -> int | None:
    return None if run.metrics is None else run.metrics.units_fulfilled


def _cost_per_unit(run: MethodRun) -> Fraction | None:
    return None if run.metrics is None else run.metrics.cost_per_fulfilled_unit_cents


def _quality(ctx: Context, instance: InstanceRun) -> list[FailureCase]:
    found: list[FailureCase] = []
    cost_first = instance.runs.get(COST_FIRST_NAME)
    for name in ctx.quality_engines:
        engine = instance.runs.get(name)
        if engine is None or _units(engine) is None:
            continue
        engine_units = int(str(_units(engine)))
        beaten_by = {
            b: int(str(_units(instance.runs[b]))) - engine_units
            for b in BASELINE_NAMES
            if b in instance.runs
            and _units(instance.runs[b]) is not None
            and int(str(_units(instance.runs[b]))) > engine_units
        }
        if beaten_by:
            found.append(
                _case(
                    ctx,
                    name,
                    "engine_fewer_units_than_baseline",
                    "quality",
                    gap=max(beaten_by.values()),
                    baselines=beaten_by,
                )
            )
        mine = _cost_per_unit(engine)
        theirs = None if cost_first is None else _cost_per_unit(cost_first)
        if mine is not None and theirs is not None and mine > theirs:
            found.append(
                _case(
                    ctx,
                    name,
                    "engine_cost_per_unit_above_cost_first",
                    "quality",
                    gap=number(mine - theirs),
                    engine_cents_per_unit=number(mine),
                    cost_first_cents_per_unit=number(theirs),
                )
            )
    return found


def detect_failures(ctx: Context, instance: InstanceRun) -> tuple[FailureCase, ...]:
    return tuple(_integrity_and_status(ctx, instance) + _quality(ctx, instance))


def detect_runtime_exceedances(
    ctx: Context, instance: InstanceRun
) -> tuple[dict[str, object], ...]:
    """Engine calls slower than the declared threshold (runtime-derived, kept separate)."""
    return tuple(
        {
            "scope": ctx.scope,
            "point": ctx.point,
            "seed": ctx.seed,
            "method": run.name,
            "runtime_seconds": run.runtime_seconds_median,
            "runtime_threshold_seconds": ENGINE_RUNTIME_THRESHOLD_SECONDS,
        }
        for run in instance.runs.values()
        if run.kind == "engine" and run.runtime_seconds_median > ENGINE_RUNTIME_THRESHOLD_SECONDS
    )


def summarize_failures(cases: Sequence[FailureCase]) -> dict[str, object]:
    """Counts by rule, category and scope, expected vs unexpected, and the worst cases per rule."""
    by_rule = Counter(c.rule for c in cases)
    unexpected_integrity = [c for c in cases if c.category == "integrity" and not c.expected]
    unexpected_status_runs = {
        (c.scope, c.point, c.seed, c.method)
        for c in cases
        if c.category == "status" and not c.expected
    }
    worst: dict[str, list[dict[str, object]]] = {}
    for rule in sorted(by_rule):
        ranked = sorted((c for c in cases if c.rule == rule), key=FailureCase.sort_key)
        worst[rule] = [c.to_json() for c in ranked[:WORST_CASES_SHOWN]]
    return {
        "total": len(cases),
        "by_rule": dict(sorted(by_rule.items())),
        "by_scope": dict(sorted(Counter(c.scope for c in cases).items())),
        "by_category": dict(sorted(Counter(c.category for c in cases).items())),
        "expected_by_declaration": sum(1 for c in cases if c.expected),
        "unexpected_integrity": len(unexpected_integrity),
        "unexpected_status_method_runs": len(unexpected_status_runs),
        "worst_per_rule": worst,
    }
