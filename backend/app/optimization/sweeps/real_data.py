"""REAL-data sections: historical (as loaded) and what-if (real demand, scaled supply quantity).

real_data_historical: scenarios current and historical_replay through loader.load_problem, exactly
as in the baseline benchmark (one lot of 216 units, no prices, no offers, no budgets). No cost or
savings number appears: with no known unit cost anywhere they are reported as None with a reason,
never 0.

real_data_whatif: the same real demand and eligible pairs, with the single lot's QUANTITY scaled
so that supply equals a stated share of total candidate demand. It is a WHAT-IF derived from the
real demand structure, NOT real supply. Only quantities change; no cost is invented, and only
fulfillment and fairness are reported.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.optimization.baselines.benchmark import RealScenarioInput
from app.optimization.baselines.metrics import exact_json
from app.optimization.models import BPS_SCALE, Problem, Scenario, SupplyLot
from app.optimization.prepare import prepare
from app.optimization.results import CURRENT_LABEL, REPLAY_LABEL
from app.optimization.sweeps.failures import (
    Context,
    FailureCase,
    detect_failures,
    detect_runtime_exceedances,
)
from app.optimization.sweeps.grids import BenchmarkPlan
from app.optimization.sweeps.methods import CORE_SPECS, engine_names, fairness_sweep_specs
from app.optimization.sweeps.runner import InstanceRun, MethodRun, Timing, run_instance
from app.optimization.sweeps.sweeps import weight_warnings
from app.optimization.sweeps.verification import verify_instance

REAL_LABEL = "REAL DATA (loader.load_problem over data/normalized and data/matching)"
WHATIF_LABEL = "WHAT-IF derived from real demand structure, NOT real supply"
REAL_COST_REASON = (
    "not computable: the real data has no known unit cost anywhere (every transfer cost is "
    "unknown and there are no supplier offers or prices)"
)
SCENARIO_LABELS = {"current": CURRENT_LABEL, "historical_replay": REPLAY_LABEL}
REAL_METRICS: tuple[str, ...] = (
    "units_fulfilled",
    "fulfillment_bps",
    "min_fairness_bps",
    "min_group_pct_of_demand",
    "jain_index",
    "groups_with_zero_fulfillment",
    "number_of_shipments",
)


@dataclass(frozen=True)
class RealOutput:
    section: dict[str, object]
    failures: tuple[FailureCase, ...]
    runtime_exceedances: tuple[dict[str, object], ...]
    verifications: tuple[dict[str, object], ...]
    method_runs: int


def _metrics_json(run: MethodRun) -> dict[str, object]:
    values = run.values()
    return {name: exact_json(values[name]) for name in REAL_METRICS}


def _base_run(run: MethodRun) -> dict[str, object]:
    row: dict[str, object] = {
        "kind": run.kind,
        "status": run.status,
        "received_digest": run.received_digest,
        "violation_count": len(run.violations),
    }
    if run.kind == "engine":
        row["limit_hit"] = run.limit_hit
        row["stage_statuses"] = ",".join(s.status for s in run.raw.stages)
    row["metrics"] = _metrics_json(run)
    return row


def _historical_run(run: MethodRun) -> dict[str, object]:
    row = _base_run(run)
    row["cost_and_savings"] = {
        "computable": False,
        "reason": REAL_COST_REASON,
        "total_cost_cents": None,
        "savings_vs_all_purchase_cents": None,
        "cost_per_fulfilled_unit_cents": None,
    }
    row["runtime_seconds_median"] = run.runtime_seconds_median
    return row


def _whatif_run(run: MethodRun) -> dict[str, object]:
    row = _base_run(run)
    row["runtime_seconds_median"] = run.runtime_seconds_median
    return row


def _facts(problem: Problem, scenario: Scenario) -> dict[str, object]:
    prep = prepare(problem, scenario)
    return {
        "n_lots": len(prep.lots),
        "n_requests": len(prep.requests),
        "n_groups": len(prep.groups),
        "n_pairs": len(prep.pairs),
        "n_offers": len(prep.offers),
        "total_demand_units": sum(r.quantity for r in prep.requests),
        "total_lot_units": sum(lot.quantity for lot in prep.lots),
        "has_budget": prep.global_budget_cents is not None or bool(prep.entity_budgets),
    }


def _detect(
    scope: str, point: str, instance: InstanceRun, names: Sequence[str]
) -> tuple[tuple[FailureCase, ...], tuple[dict[str, object], ...]]:
    ctx = Context(scope, point, None, quality_engines=names)
    return detect_failures(ctx, instance), detect_runtime_exceedances(ctx, instance)


def run_historical(plan: BenchmarkPlan, item: RealScenarioInput) -> RealOutput:
    specs = fairness_sweep_specs(plan)
    timing = Timing(plan.repeats.baselines, plan.repeats.real_data)
    instance = run_instance(item.problem, item.scenario, specs, item.arrival_order, timing)
    verification = verify_instance(instance)
    failures, slow = _detect("real_data:historical", item.scenario, instance, engine_names(specs))
    section: dict[str, object] = {
        "data_kind": "real",
        "label": REAL_LABEL,
        "scenario": item.scenario,
        "scenario_label": SCENARIO_LABELS[item.scenario],
        "facts": _facts(item.problem, item.scenario),
        "cost_data_available": False,
        "cost_reason": REAL_COST_REASON,
        "instance_digest": instance.instance_digest,
        "constraints_identical": verification["constraints_identical"],
        "runs": {name: _historical_run(run) for name, run in instance.runs.items()},
        "weighted_mode_notes": weight_warnings([instance], specs),
    }
    return RealOutput(section, failures, slow, (verification,), len(instance.runs))


def scaled_problem(problem: Problem, quantity: int) -> Problem:
    """The same demand and pairs; the single lot's quantity replaced (quantities only)."""
    if len(problem.lots) != 1:
        raise ValueError(f"what-if scaling needs exactly one lot, got {len(problem.lots)}")
    lot = problem.lots[0]
    scaled = SupplyLot(lot_id=lot.lot_id, device_type=lot.device_type, quantity=quantity)
    return problem.model_copy(update={"lots": (scaled,)})


def whatif_points(
    problem: Problem, scenario: Scenario, percents: Sequence[int]
) -> list[tuple[str, int, bool]]:
    """(point key, lot units, is the real value): the real quantity first, then the percents."""
    demand = sum(r.quantity for r in prepare(problem, scenario).requests)
    real = problem.lots[0].quantity
    points = [("real_value", real, True)]
    points += [(f"percent_{p}", demand * p // 100, False) for p in percents]
    return points


def _whatif_point(
    plan: BenchmarkPlan, item: RealScenarioInput, key: str, units: int, is_real: bool
) -> RealOutput:
    problem = item.problem if is_real else scaled_problem(item.problem, units)
    timing = Timing(plan.repeats.baselines, plan.repeats.real_data)
    instance = run_instance(problem, item.scenario, CORE_SPECS, item.arrival_order, timing)
    verification = verify_instance(instance)
    scope = f"real_data:whatif:{item.scenario}"
    failures, slow = _detect(scope, key, instance, engine_names(CORE_SPECS))
    facts = _facts(problem, item.scenario)
    demand = int(str(facts["total_demand_units"]))
    section: dict[str, object] = {
        "point": key,
        "is_real_value": is_real,
        "lot_units": units,
        "supply_bps_of_candidate_demand": BPS_SCALE * units // demand,
        "instance_digest": instance.instance_digest,
        "constraints_identical": verification["constraints_identical"],
        "runs": {name: _whatif_run(run) for name, run in instance.runs.items()},
    }
    return RealOutput(section, failures, slow, (verification,), len(instance.runs))


def run_whatif(plan: BenchmarkPlan, item: RealScenarioInput) -> RealOutput:
    outputs = [
        _whatif_point(plan, item, key, units, is_real)
        for key, units, is_real in whatif_points(
            item.problem, item.scenario, plan.whatif_percent_grid
        )
    ]
    section: dict[str, object] = {
        "data_kind": "what_if_derived_from_real_demand",
        "label": WHATIF_LABEL,
        "scenario": item.scenario,
        "scenario_label": SCENARIO_LABELS[item.scenario],
        "facts": _facts(item.problem, item.scenario),
        "note": (
            "Only the lot quantity changes; demand, eligible pairs and (absent) costs are the "
            "real ones. No cost is invented and none is reported."
        ),
        "points": [o.section for o in outputs],
    }
    return RealOutput(
        section,
        tuple(f for o in outputs for f in o.failures),
        tuple(e for o in outputs for e in o.runtime_exceedances),
        tuple(v for o in outputs for v in o.verifications),
        sum(o.method_runs for o in outputs),
    )
