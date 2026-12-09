"""Allocation engine: staged (lexicographic) or weighted CP-SAT solve with explainable output.

Every solve is single-threaded with a fixed seed and a deterministic-time limit, so the same
input always gives the same result. Wall time is recorded for information only.
"""

import math
from dataclasses import dataclass
from typing import cast

from ortools.sat.python import cp_model

from app.optimization.explain import ExplainOptions, Explanation, explain_solution
from app.optimization.model_builder import (
    ENTITY_BUDGET_PREFIX,
    FLOOR_NAME,
    GLOBAL_BUDGET_NAME,
    Built,
    Expr,
    build_model,
    ensure_magnitude,
    tiebreak_objectives,
)
from app.optimization.models import BPS_SCALE, Problem, SolveConfig
from app.optimization.notices import build_warnings
from app.optimization.prepare import Prepared, prepare
from app.optimization.results import (
    CURRENT_LABEL,
    REPLAY_LABEL,
    BudgetCheck,
    InfeasibilityCore,
    ObjectiveBreakdown,
    OverallStatus,
    Result,
    StageReport,
    StageStatus,
)
from app.optimization.solution import SolutionValues, read_values

SOLVED_STATUSES = frozenset({"OPTIMAL", "FEASIBLE"})
COST_STAGE = "cost"
BUDGET_NOT_EVALUABLE_WARNING = (
    "Budget(s) are not evaluable while any cost in play is unknown; nothing was solved. "
    "Unknown cost is never treated as 0 and budgets are never enforced on known costs only."
)
DETERMINISTIC_TIME_DIGITS = 6


class ModelInvalidError(RuntimeError):
    """CP-SAT rejected the model it was given: a bug in the model builder, not in the data."""


def raise_if_model_invalid(status_name: str, detail: str) -> None:
    if status_name == "MODEL_INVALID":
        raise ModelInvalidError(f"CP-SAT rejected the model: {detail}")


@dataclass(frozen=True)
class StageSpec:
    name: str
    expr: Expr
    maximize: bool = False
    skip_reason: str | None = None


@dataclass(frozen=True)
class StageRun:
    reports: tuple[StageReport, ...]
    values: SolutionValues | None
    status: OverallStatus
    core: InfeasibilityCore | None
    notes: tuple[str, ...]


def budget_check(prep: Prepared) -> BudgetCheck | None:
    """A budget is evaluable only when every cost in play is known."""
    if not prep.budgets_set or not prep.any_unknown_cost:
        return None
    return BudgetCheck(
        budgets_set=prep.budgets_set,
        offending_lots=tuple(sorted({p.lot_id for p in prep.unknown_cost_pairs})),
        offending_offers=tuple(sorted(o.offer_id for o in prep.unknown_cost_offers)),
        offending_pair_count=len(prep.unknown_cost_pairs),
    )


def _family(name: str) -> str:
    return "entity_budget" if name.startswith(ENTITY_BUDGET_PREFIX) else name


def _core(built: Built, solver: cp_model.CpSolver) -> InfeasibilityCore:
    indices = set(solver.sufficient_assumptions_for_infeasibility())
    names = [n for n, literal in built.assumptions.items() if literal.index in indices]
    order = {FLOOR_NAME: 0, GLOBAL_BUDGET_NAME: 1}
    names.sort(key=lambda n: (order.get(n, 2), n))
    families = tuple(dict.fromkeys(_family(n) for n in names))
    if names:
        text = "Infeasible because of: " + ", ".join(names)
    else:
        text = "Infeasible with no assumption in the core"
    return InfeasibilityCore(constraints=tuple(names), families=families, explanation=text)


def _bound(solver: cp_model.CpSolver) -> float | None:
    value = solver.best_objective_bound
    return value if math.isfinite(value) else None


def _solve_stage(
    built: Built, spec: StageSpec, config: SolveConfig, hint: SolutionValues | None
) -> tuple[StageReport, SolutionValues | None, InfeasibilityCore | None]:
    model = built.model
    (model.maximize if spec.maximize else model.minimize)(spec.expr)
    model.clear_hints()  # type: ignore[no-untyped-call]  # ortools ships this one untyped
    if hint is not None:
        for var in built.all_vars:
            model.add_hint(var, hint.by_index[var.index])
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = config.random_seed
    solver.parameters.max_deterministic_time = config.max_deterministic_time
    status = solver.solve(model)
    name = cast(StageStatus, solver.status_name(status))
    raise_if_model_invalid(name, model.validate() or solver.solution_info())
    report = StageReport(
        name=spec.name,
        status=name,
        deterministic_time=round(solver.deterministic_time, DETERMINISTIC_TIME_DIGITS),
        wall_time_seconds=solver.wall_time,
    )
    if name in SOLVED_STATUSES:
        values = read_values(solver, built)
        report = report.model_copy(
            update={"objective": solver.value(spec.expr), "best_bound": _bound(solver)}
        )
        return report, values, None
    core = _core(built, solver) if name == "INFEASIBLE" else None
    return report, None, core


def _fix_optimum(built: Built, spec: StageSpec, objective: int) -> None:
    built.model.add(spec.expr >= objective if spec.maximize else spec.expr <= objective)


def _overall(reports: list[StageReport]) -> OverallStatus:
    ran = [r.status for r in reports if r.status != "SKIPPED"]
    return "OPTIMAL" if all(s == "OPTIMAL" for s in ran) else "FEASIBLE"


def run_stages(
    built: Built,
    specs: list[StageSpec],
    config: SolveConfig,
    hint: SolutionValues | None = None,
) -> StageRun:
    """Solve stages in order. Each stage's optimum becomes a constraint for the next one and
    its solution is passed on as a hint."""
    reports: list[StageReport] = []
    values: SolutionValues | None = hint
    notes: list[str] = []
    for spec in specs:
        if spec.skip_reason is not None:
            reports.append(
                StageReport(name=spec.name, status="SKIPPED", skipped_reason=spec.skip_reason)
            )
            continue
        report, new_values, core = _solve_stage(built, spec, config, values)
        reports.append(report)
        if report.status == "INFEASIBLE":
            return StageRun(tuple(reports), None, "INFEASIBLE", core, tuple(notes))
        if new_values is None:
            notes.append(
                f"Stage {spec.name} ended with status {report.status} before finding a solution."
            )
            status: OverallStatus = "FEASIBLE" if values is not None else "UNKNOWN"
            return StageRun(tuple(reports), values, status, None, tuple(notes))
        values = new_values
        if report.objective is not None:
            _fix_optimum(built, spec, report.objective)
    return StageRun(tuple(reports), values, _overall(reports), None, tuple(notes))


def _tiebreak_specs(built: Built) -> list[StageSpec]:
    reason = None if built.x or built.y else "no transfer or purchase option in play"
    return [StageSpec(n, e, False, reason) for n, e in tiebreak_objectives(built)]


def _staged_specs(built: Built, prep: Prepared, config: SolveConfig) -> list[StageSpec]:
    specs: list[StageSpec] = []
    for name in config.priority:
        if name == "fairness":
            reason = (
                None
                if any(g.serviceable for g in prep.groups)
                else ("no serviceable fairness group (every group has cap 0)")
            )
            specs.append(StageSpec(name, built.m, True, reason))
        elif name == "fulfillment":
            reason = None if built.u else "no demand"
            specs.append(StageSpec(name, built.unmet_expr(), False, reason))
        else:
            specs.append(
                StageSpec(COST_STAGE, built.cost_expr(), False, _cost_skip_reason(built, prep))
            )
    return specs + _tiebreak_specs(built)


def _cost_skip_reason(built: Built, prep: Prepared) -> str | None:
    if prep.any_unknown_cost:
        count = len(prep.unknown_cost_pairs) + len(prep.unknown_cost_offers)
        return f"{count} option(s) in play have unknown cost; cost cannot be minimised"
    if not built.spend_terms:
        return "no transfer or purchase option in play"
    return None


def _weighted_spec(built: Built, prep: Prepared, config: SolveConfig) -> tuple[StageSpec, bool]:
    w = config.weights
    include_cost = not prep.any_unknown_cost and bool(built.spend_terms)
    demand = sum(r.quantity for r in prep.requests)
    bound = w.fulfillment * demand + w.fairness * BPS_SCALE
    terms: list[tuple[Expr, int]] = [(built.unmet_expr(), w.fulfillment), (built.m, -w.fairness)]
    if include_cost:
        bound += w.cost * built.cost_bound()
        terms.append((built.cost_expr(), w.cost))
    expr = (
        cp_model.LinearExpr.weighted_sum([e for e, _ in terms], [c for _, c in terms])
        + w.fairness * BPS_SCALE
    )
    ensure_magnitude(bound, "weighted objective")
    reason = None if built.u else "no demand"
    return StageSpec("weighted", expr, False, reason), include_cost


def _freeze_weighted_terms(
    built: Built, prep: Prepared, config: SolveConfig, values: SolutionValues, include_cost: bool
) -> None:
    """Freeze each weighted term separately, so the tie-break cannot trade one term for another
    when the combined objective ties (for example by shipping fewer units)."""
    w = config.weights
    if w.fulfillment > 0:
        built.model.add(built.unmet_expr() <= sum(values.u.values()))
    if w.fairness > 0 and any(g.serviceable for g in prep.groups):
        built.model.add(built.m >= values.m)
    if include_cost and w.cost > 0:
        spend = sum(t.unit_cost_cents * values.by_index[t.var.index] for t in built.spend_terms)
        built.model.add(built.cost_expr() <= spend)


def _run_weighted(built: Built, prep: Prepared, config: SolveConfig) -> tuple[StageRun, bool]:
    spec, include_cost = _weighted_spec(built, prep, config)
    first = run_stages(built, [spec], config)
    if first.values is None or first.status == "INFEASIBLE":
        return first, include_cost
    _freeze_weighted_terms(built, prep, config, first.values, include_cost)
    second = run_stages(built, _tiebreak_specs(built), config, hint=first.values)
    merged = StageRun(
        reports=first.reports + second.reports,
        values=second.values if second.values is not None else first.values,
        status=first.status if second.status == "OPTIMAL" else "FEASIBLE",
        core=None,
        notes=first.notes + second.notes,
    )
    return merged, include_cost


def _breakdown(
    config: SolveConfig, explanation: Explanation, include_cost: bool
) -> ObjectiveBreakdown:
    w = config.weights
    minimum = explanation.groups.min_fairness_bps
    shortfall = 0 if minimum is None else BPS_SCALE - minimum
    fulfillment = w.fulfillment * explanation.units_unmet
    cost = w.cost * explanation.costs.known_cost_cents if include_cost else None
    fairness = w.fairness * shortfall
    return ObjectiveBreakdown(
        fulfillment_term=fulfillment,
        cost_term=cost,
        fairness_term=fairness,
        total=fulfillment + (cost or 0) + fairness,
    )


def _empty_result(prep: Prepared, config: SolveConfig, status: OverallStatus) -> Result:
    return Result(
        scenario=config.scenario,
        scenario_label=REPLAY_LABEL if config.scenario == "historical_replay" else CURRENT_LABEL,
        mode=config.mode,
        priority=config.priority if config.mode == "staged" else None,
        weights=config.weights if config.mode == "weighted" else None,
        floor_bps=config.floor_bps,
        status=status,
        warnings=prep.warnings,
    )


def solve(problem: Problem, config: SolveConfig | None = None) -> Result:
    """Allocate lots and offers to requests. Pure: the inputs are never modified."""
    config = config or SolveConfig()
    prep = prepare(problem, config.scenario)
    check = budget_check(prep)
    if check is not None:
        return _empty_result(prep, config, "BUDGET_NOT_EVALUABLE").model_copy(
            update={
                "budget_check": check,
                "warnings": (
                    *prep.warnings,
                    BUDGET_NOT_EVALUABLE_WARNING,
                ),
            }
        )
    built = build_model(prep, config.floor_bps)
    include_cost = False
    if config.mode == "staged":
        run = run_stages(built, _staged_specs(built, prep, config), config)
    else:
        run, include_cost = _run_weighted(built, prep, config)
    base = _empty_result(prep, config, run.status).model_copy(update={"stages": run.reports})
    if run.values is None:
        return base.model_copy(
            update={
                "infeasibility_core": run.core,
                "warnings": (*prep.warnings, *run.notes),
            }
        )
    cost_ran = any(r.name == COST_STAGE and r.status != "SKIPPED" for r in run.reports)
    fairness_ran = config.mode == "staged" and any(
        r.name == "fairness" and r.status != "SKIPPED" for r in run.reports
    )
    options = ExplainOptions(
        floor_bps=config.floor_bps,
        fairness_stage_ran=fairness_ran,
        cost_considered=cost_ran or include_cost,
        cost_stage_ran=cost_ran,
    )
    explanation = explain_solution(prep, run.values, options)
    max_unit_cost = max((t.unit_cost_cents for t in built.spend_terms), default=None)
    warnings = build_warnings(prep, config, explanation, max_unit_cost, include_cost)
    return base.model_copy(
        update={
            "decisions": explanation.decisions,
            "unmet": explanation.unmet,
            "groups": explanation.groups.groups,
            "unserviceable_groups": explanation.groups.unserviceable,
            "min_fairness_bps": explanation.groups.min_fairness_bps,
            "bottleneck_group": explanation.groups.bottleneck,
            "lots": explanation.lots,
            "offers": explanation.offers,
            "costs": explanation.costs,
            "objective_breakdown": (
                _breakdown(config, explanation, include_cost) if config.mode == "weighted" else None
            ),
            "zero_slack_constraints": explanation.zero_slack,
            "total_demand_units": explanation.total_demand_units,
            "units_transferred": explanation.units_transferred,
            "units_purchased": explanation.units_purchased,
            "units_unmet": explanation.units_unmet,
            "warnings": (*warnings, *run.notes),
        }
    )
