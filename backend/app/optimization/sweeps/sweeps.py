"""Run the four one-factor sweeps (SYNTHETIC) and build their JSON sections.

Sweep 1 budget, sweep 2 inventory shortage, sweep 3 transportation cost, sweep 4 fairness
weights (weighted-mode grid plus all six staged priority permutations). Every method of an
instance receives the identical problem. Nothing here chooses or filters results.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.optimization.baselines.metrics import Number
from app.optimization.models import Scenario
from app.optimization.sweeps.failures import (
    Context,
    FailureCase,
    detect_failures,
    detect_runtime_exceedances,
)
from app.optimization.sweeps.grids import WEIGHT_FULFILLMENT, BenchmarkPlan
from app.optimization.sweeps.instances import (
    SYNTHETIC_LABEL,
    GridPoint,
    budget_points,
    build_problem,
    fairness_point,
    instance_facts_extended,
    supply_points,
    transport_points,
)
from app.optimization.sweeps.methods import (
    BASELINE_NAMES,
    CORE_SPECS,
    MethodSpec,
    engine_names,
    fairness_sweep_specs,
)
from app.optimization.sweeps.runner import InstanceRun, Timing, run_instance
from app.optimization.sweeps.sections import point_section, runtime_block
from app.optimization.sweeps.verification import verify_instance

SWEEP_FACTORS: dict[str, str] = {
    "budget": "global budget as a share of the cost to serve all demand",
    "supply": "total lot supply as a share of total demand",
    "transport": "multiplier on every transfer unit cost (budget fixed in cents)",
    "fairness_weights": "engine weights (weighted mode) and staged priority order",
}
TRADEOFF_METRICS: tuple[str, ...] = (
    "units_fulfilled",
    "fulfillment_bps",
    "min_fairness_bps",
    "jain_index",
    "number_of_shipments",
    "total_cost_cents",
    "cost_per_fulfilled_unit_cents",
)
SCENARIO: Scenario = "current"


@dataclass(frozen=True)
class PooledInstance:
    digest: str
    values: dict[str, dict[str, Number]]


@dataclass(frozen=True)
class SweepOutput:
    sections: dict[str, object]
    failures: tuple[FailureCase, ...]
    runtime_exceedances: tuple[dict[str, object], ...]
    verifications: tuple[dict[str, object], ...]
    method_runs: int
    engine_runs: int
    pooled: tuple[PooledInstance, ...]


def _header(point: GridPoint) -> dict[str, object]:
    return {
        "data_kind": "synthetic",
        "label": SYNTHETIC_LABEL,
        "sweep": point.sweep,
        "point": point.key,
        "description": point.label,
        "value_bps": point.value_bps,
        "regime": {
            "lot_supply_bps_of_demand": point.regime.supply_bps,
            "offer_capacity_bps_of_demand": point.regime.offer_capacity_bps,
            "global_budget_bps_of_serve_all_cost": point.regime.budget_bps_of_serve_all_cost,
            "transfer_cost_bps_of_generated": point.overrides.transfer_cost_bps,
        },
    }


@dataclass(frozen=True)
class PointOutput:
    section: dict[str, object]
    failures: tuple[FailureCase, ...]
    exceedances: tuple[dict[str, object], ...]
    instances: tuple[InstanceRun, ...]
    verifications: tuple[dict[str, object], ...]


def run_point(
    plan: BenchmarkPlan,
    point: GridPoint,
    specs: Sequence[MethodSpec],
    timing: Timing,
    scope: str,
    seeds: Sequence[int],
) -> PointOutput:
    """One grid point: every seed, every method. Returns the section and the raw material."""
    problems = [build_problem(point, seed) for seed in seeds]
    facts = [instance_facts_extended(p) for p in problems]
    instances = [run_instance(p, SCENARIO, specs, None, timing) for p in problems]
    verifications = [verify_instance(i) for i in instances]
    engines = engine_names(specs)
    failures: list[FailureCase] = []
    exceedances: list[dict[str, object]] = []
    for seed, inst in zip(seeds, instances, strict=True):
        ctx = Context(scope, point.key, seed, quality_engines=engines)
        failures += detect_failures(ctx, inst)
        exceedances += detect_runtime_exceedances(ctx, inst)
    section = point_section(
        _header(point),
        seeds,
        facts,
        instances,
        verifications,
        [s.name for s in specs],
        engines,
        plan.bootstrap_resamples,
    )
    return PointOutput(
        section, tuple(failures), tuple(exceedances), tuple(instances), tuple(verifications)
    )


def _pooled(instances: Sequence[InstanceRun]) -> list[PooledInstance]:
    return [
        PooledInstance(i.instance_digest, {name: run.values() for name, run in i.runs.items()})
        for i in instances
    ]


def run_sweep(
    plan: BenchmarkPlan, name: str, points: Sequence[GridPoint], specs: Sequence[MethodSpec]
) -> SweepOutput:
    timing = Timing(plan.repeats.baselines, plan.repeats.sweeps)
    scope = f"sweep:{name}"
    sections: list[object] = []
    failures: list[FailureCase] = []
    exceedances: list[dict[str, object]] = []
    verifications: list[dict[str, object]] = []
    pooled: list[PooledInstance] = []
    all_instances: list[InstanceRun] = []
    for point in points:
        out = run_point(plan, point, specs, timing, scope, plan.sweep_seeds)
        sections.append(out.section)
        failures += out.failures
        exceedances += out.exceedances
        verifications += out.verifications
        pooled += _pooled(out.instances)
        all_instances += out.instances
    body: dict[str, object] = {
        "sweep": name,
        "factor": SWEEP_FACTORS[name],
        "points": sections,
        "runtime_seconds_all_points": runtime_block(all_instances, [s.name for s in specs]),
    }
    return SweepOutput(
        body,
        tuple(failures),
        tuple(exceedances),
        tuple(verifications),
        len(verifications) * len(specs),
        len(verifications) * len(engine_names(specs)),
        tuple(pooled),
    )


def _tradeoff_row(spec: MethodSpec, aggregates: dict[str, object]) -> dict[str, object]:
    row: dict[str, object] = {"method": spec.name, **spec.describe()}
    if spec.weights is not None:
        row["w_fulfillment"] = spec.weights.fulfillment
        row["w_cost"] = spec.weights.cost
        row["w_fairness"] = spec.weights.fairness
    metrics = aggregates[spec.name]
    for metric in TRADEOFF_METRICS:
        stat = metrics[metric]  # type: ignore[index]
        row[f"mean_{metric}"] = stat["mean"]
        row[f"n_{metric}"] = stat["n"]
    return row


EXCHANGE_RATE_PREFIX = "Weights imply"
COST_DOMINATES_PREFIX = "Cost dominates"
COST_OMITTED_PREFIX = "Weighted cost term omitted"


def weight_warnings(
    instances: Sequence[InstanceRun], specs: Sequence[MethodSpec]
) -> dict[str, object]:
    """Per weighted config: the engine's exchange-rate warning (exact text) and how many
    instances also carried the cost-dominates and cost-omitted notes."""
    out: dict[str, object] = {}
    for spec in specs:
        if spec.mode != "weighted" or spec.kind != "engine":
            continue
        notes = [inst.runs[spec.name].raw.weighted_notes for inst in instances]
        exchange = [n for per in notes for n in per if n.startswith(EXCHANGE_RATE_PREFIX)]
        out[spec.name] = {
            "exchange_rate_warning": exchange[0] if exchange else None,
            "instances_with_exchange_rate_warning": sum(
                1 for per in notes if any(n.startswith(EXCHANGE_RATE_PREFIX) for n in per)
            ),
            "instances_with_cost_dominates_note": sum(
                1 for per in notes if any(n.startswith(COST_DOMINATES_PREFIX) for n in per)
            ),
            "instances_with_cost_term_omitted_note": sum(
                1 for per in notes if any(n.startswith(COST_OMITTED_PREFIX) for n in per)
            ),
        }
    return out


def run_fairness_sweep(plan: BenchmarkPlan) -> SweepOutput:
    """Weighted grid (w_fulfillment fixed) x staged permutations; baselines once per instance."""
    specs = fairness_sweep_specs(plan)
    timing = Timing(plan.repeats.baselines, plan.repeats.weight_grid)
    point = fairness_point()
    out = run_point(plan, point, specs, timing, "sweep:fairness_weights", plan.fairness_seeds)
    section = out.section
    aggregates = section["aggregates"]
    section["weighted_mode_notes"] = weight_warnings(out.instances, specs)
    section["w_fulfillment"] = WEIGHT_FULFILLMENT
    section["tradeoff_curve"] = [
        _tradeoff_row(s, aggregates)  # type: ignore[arg-type]
        for s in specs
        if s.kind == "engine"
    ]
    section["reference_baselines"] = [
        _tradeoff_row(s, aggregates)  # type: ignore[arg-type]
        for s in specs
        if s.name in BASELINE_NAMES
    ]
    body: dict[str, object] = {
        "sweep": "fairness_weights",
        "factor": SWEEP_FACTORS["fairness_weights"],
        "points": [section],
        "runtime_seconds_all_points": runtime_block(out.instances, [s.name for s in specs]),
    }
    return SweepOutput(
        body,
        out.failures,
        out.exceedances,
        out.verifications,
        len(out.verifications) * len(specs),
        len(out.verifications) * len(engine_names(specs)),
        tuple(_pooled(out.instances)),
    )


def run_all_sweeps(plan: BenchmarkPlan) -> dict[str, SweepOutput]:
    return {
        "budget": run_sweep(plan, "budget", budget_points(plan), CORE_SPECS),
        "supply": run_sweep(plan, "supply", supply_points(plan), CORE_SPECS),
        "transport": run_sweep(plan, "transport", transport_points(plan), CORE_SPECS),
        "fairness_weights": run_fairness_sweep(plan),
    }
