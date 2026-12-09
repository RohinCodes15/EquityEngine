"""Assemble the SolveReport of a finished Result: status, timeouts, limitations, trade-offs.

No measured wall time ever enters a string; only configured limits and deterministic values do.
"""

from app.optimization.models import SolveConfig
from app.optimization.results import Result, StageReport
from app.optimization.solve_report import SolveLimits, SolveReport, StageOutcome
from app.optimization.tradeoffs import build_tradeoffs

DETERMINISTIC_TIME_DIGITS = 6
TIMED_OUT_STATUSES = frozenset({"FEASIBLE", "UNKNOWN"})
WHOLE_UNITS = (
    "Quantities are whole units: whole-unit rounding favours small requests when several "
    "requester entities compete for scarce supply."
)
PER_ENTITY = (
    "Fairness is measured per requester entity and device type (mostly districts), not per school."
)
WEIGHTED_NOTE = (
    "Weighted mode combines unit-less weights into one objective; the plan depends on the implied "
    "exchange rate between units, cents and basis points."
)


def _outcome(stage: StageReport) -> StageOutcome:
    return StageOutcome(
        name=stage.name,
        status=stage.status,
        timed_out=stage.status in TIMED_OUT_STATUSES,
        limit_hit=stage.limit_hit,
        deterministic_time=stage.deterministic_time,
        wall_time_seconds=stage.wall_time_seconds,
    )


def _stage_limitations(stage: StageOutcome, limits: SolveLimits) -> list[str]:
    if not stage.timed_out:
        return []
    found = "a feasible plan was found" if stage.status == "FEASIBLE" else "no plan was found"
    not_proven = (
        f"Stage {stage.name} ended {stage.status}, not proven optimal ({found}; later stages "
        "optimise only within its best value)."
    )
    limit = (
        f"Time limit reached in stage {stage.name} (stopped by: {stage.limit_hit}; "
        f"max_deterministic_time={limits.max_deterministic_time}s, "
        f"max_wall_seconds={limits.max_wall_seconds}s per solve)."
    )
    return [not_proven, limit]


def _fairness_secondary(result: Result, config: SolveConfig) -> list[str]:
    if result.mode != "staged" or config.priority[0] == "fairness":
        return []
    rank = config.priority.index("fairness") + 1
    shown = "unknown" if result.min_fairness_bps is None else f"{result.min_fairness_bps} bps"
    note = (
        f"Fairness is priority {rank} of 3: it is optimised only among plans that keep the "
        "earlier priorities optimal, so the minimum group fairness can be lower than the "
        f"fairness_first optimum (this plan: {shown}); a group may receive little or nothing."
    )
    return [note]


def _limitations(
    result: Result, config: SolveConfig, stages: tuple[StageOutcome, ...], limits: SolveLimits
) -> tuple[str, ...]:
    notes: list[str] = []
    for stage in stages:
        notes += _stage_limitations(stage, limits)
    for stage_report in result.stages:
        if stage_report.name == "cost" and stage_report.status == "SKIPPED":
            notes.append(f"Cost stage skipped: {stage_report.skipped_reason}.")
    if result.status == "BUDGET_NOT_EVALUABLE" and result.budget_check is not None:
        notes.append(
            f"Budget not evaluable ({', '.join(result.budget_check.budgets_set)}): a cost in play "
            "is unknown, so nothing was solved."
        )
    guard = result.weight_safeguard
    if guard is not None and guard.scaled:
        notes.append(
            f"Weights scaled: w_fulfillment {guard.weights_requested.fulfillment} -> "
            f"{guard.weights_effective.fulfillment} (safe minimum {guard.safe_min_w_fulfillment})."
        )
    if guard is not None and guard.unsafe:
        notes.append("Weights unsafe: auto-scaling is off and w_fulfillment is below the minimum.")
    notes += _fairness_secondary(result, config)
    notes += [WEIGHTED_NOTE] if result.mode == "weighted" else []
    return (*notes, WHOLE_UNITS, PER_ENTITY)


def build_solve_report(result: Result, config: SolveConfig) -> SolveReport:
    limits = SolveLimits(
        max_deterministic_time=config.max_deterministic_time,
        max_wall_seconds=config.max_wall_seconds,
        random_seed=config.random_seed,
    )
    stages = tuple(_outcome(s) for s in result.stages)
    ran = [s for s in stages if s.status != "SKIPPED"]
    return SolveReport(
        overall_status=result.status,
        optimality_proven=result.status == "OPTIMAL" and all(s.status == "OPTIMAL" for s in ran),
        timed_out=any(s.timed_out for s in stages),
        stages=stages,
        total_deterministic_time=round(
            sum(s.deterministic_time for s in stages), DETERMINISTIC_TIME_DIGITS
        ),
        total_wall_time_seconds=sum(s.wall_time_seconds for s in stages),
        limits=limits,
        limitations=_limitations(result, config, stages, limits),
        tradeoffs=build_tradeoffs(result, config),
    )
