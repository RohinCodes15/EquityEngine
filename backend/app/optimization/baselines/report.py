"""Shape benchmark runs into the JSON report sections (no computation of its own)."""

from collections import Counter
from collections.abc import Mapping, Sequence

from app.optimization.baselines.aggregate import (
    METRIC_DIRECTIONS,
    aggregate_metric,
    aggregate_runtime,
    baseline_beats_engine,
    win_tie_loss,
)
from app.optimization.baselines.metrics import METRIC_FIELDS, Metrics, exact_json, metrics_json
from app.optimization.baselines.outcome import ALGORITHM_NAMES
from app.optimization.baselines.run_record import RunRecord
from app.optimization.baselines.synthetic import Regime, instance_facts
from app.optimization.models import Problem
from app.optimization.prepare import Prepared

AGGREGATED_FIELDS: tuple[str, ...] = tuple(f for f in METRIC_FIELDS if not f.endswith("_complete"))
TABLE_FIELDS: tuple[str, ...] = (
    "units_fulfilled",
    "fulfillment_bps",
    "min_fairness_bps",
    "jain_index",
    "groups_with_zero_fulfillment",
    "transfer_cost_cents",
    "procurement_cost_cents",
)


def _metrics(record: RunRecord) -> Metrics:
    metrics = record.evaluation.metrics
    if metrics is None:
        raise ValueError(f"{record.name} has no metrics (infeasible runs never reach the report)")
    return metrics


def run_json(record: RunRecord) -> dict[str, object]:
    return {
        "kind": record.kind,
        "status": record.status,
        "budget_check": record.evaluation.budgets,
        "violations": list(record.evaluation.violations),
        "warnings": list(record.warnings),
        "metrics": metrics_json(_metrics(record)),
        "runtime_seconds_median": record.runtime_seconds_median,
    }


def real_facts(prep: Prepared, label: str, order_rule: str) -> dict[str, object]:
    return {
        "scenario": prep.scenario,
        "label": label,
        "n_lots": len(prep.lots),
        "n_requests": len(prep.requests),
        "n_groups": len(prep.groups),
        "n_pairs": len(prep.pairs),
        "n_offers": len(prep.offers),
        "total_demand_units": sum(r.quantity for r in prep.requests),
        "total_lot_units": sum(lot.quantity for lot in prep.lots),
        "global_budget_cents": prep.global_budget_cents,
        "arrival_order_rule": order_rule,
    }


def _instance_row(seed: int, problem: Problem, runs: Mapping[str, RunRecord]) -> dict[str, object]:
    table: dict[str, object] = {}
    for name, record in runs.items():
        metrics = _metrics(record)
        row: dict[str, object] = {"status": record.status}
        row.update({f: exact_json(getattr(metrics, f)) for f in TABLE_FIELDS})
        table[name] = row
    return {"seed": seed, "facts": instance_facts(problem), "runs": table}


def _aggregates(records: Sequence[RunRecord]) -> dict[str, object]:
    metrics = [_metrics(r) for r in records]
    result: dict[str, object] = {
        field: aggregate_metric([getattr(m, field) for m in metrics]) for field in AGGREGATED_FIELDS
    }
    result["runtime_seconds_median"] = aggregate_runtime(
        [r.runtime_seconds_median for r in records]
    )
    return result


def regime_section(
    regime: Regime,
    seeds: Sequence[int],
    problems: Sequence[Problem],
    instances: Sequence[Mapping[str, RunRecord]],
    engine_names: Sequence[str],
) -> dict[str, object]:
    names = [*ALGORITHM_NAMES, *engine_names]
    by_name = {n: [inst[n] for inst in instances] for n in names}
    counts = {
        name: dict(sorted(Counter(r.status for r in by_name[name]).items())) for name in names
    }
    wtl: dict[str, dict[str, dict[str, dict[str, int]]]] = {}
    beats: list[dict[str, object]] = []
    for engine_name in engine_names:
        engine_metrics = [_metrics(r) for r in by_name[engine_name]]
        wtl[engine_name] = {}
        for baseline in ALGORITHM_NAMES:
            per_metric = win_tie_loss(engine_metrics, [_metrics(r) for r in by_name[baseline]])
            wtl[engine_name][baseline] = per_metric
            beats += baseline_beats_engine(engine_name, baseline, per_metric)
    return {
        "label": "SYNTHETIC (generated, not real data, not real prices)",
        "n_instances": len(instances),
        "seeds": list(seeds),
        "status_counts": counts,
        "engine_status_counts": {n: counts[n] for n in engine_names},
        "metric_directions": dict(METRIC_DIRECTIONS),
        "aggregates": {name: _aggregates(by_name[name]) for name in names},
        "win_tie_loss": wtl,
        "baseline_beats_engine": beats,
        "per_instance": [
            _instance_row(seed, problem, inst)
            for seed, problem, inst in zip(seeds, problems, instances, strict=True)
        ],
    }
