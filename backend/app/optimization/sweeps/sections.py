"""Aggregate the instances of one grid point into a JSON section (no computation in markdown).

For each method: mean, median, min, max across seeds. For each engine config against each
baseline and metric: win/tie/loss, mean paired difference (engine - baseline) and a 95%
percentile-bootstrap CI. n per point is small (the seed count); read the CIs accordingly.
"""

from collections import Counter
from collections.abc import Mapping, Sequence

from app.optimization.baselines.metrics import Number
from app.optimization.sweeps.costs import pairwise_savings
from app.optimization.sweeps.grids import BOOTSTRAP_SEED, PAIRED_METRICS
from app.optimization.sweeps.methods import BASELINE_NAMES
from app.optimization.sweeps.rows import instance_row
from app.optimization.sweeps.runner import InstanceRun
from app.optimization.sweeps.stats import paired_cell, runtime_summary, savings_summary, summarize

FACT_SUMMARY_KEYS: tuple[str, ...] = (
    "n_lots",
    "n_requests",
    "n_entities",
    "n_offers",
    "n_pairs",
    "total_demand_units",
    "total_lot_units",
    "total_offer_capacity",
    "lot_supply_bps_of_demand",
    "serve_all_cost_cents",
    "global_budget_cents",
    "budget_bps_of_serve_all_cost",
    "mean_transfer_unit_cost_cents",
    "mean_offer_price_cents",
)


def metric_series(instances: Sequence[InstanceRun], method: str, metric: str) -> list[Number]:
    return [inst.runs[method].values()[metric] for inst in instances]


def aggregates(instances: Sequence[InstanceRun], methods: Sequence[str]) -> dict[str, object]:
    return {
        m: {metric: summarize(metric_series(instances, m, metric)) for metric in PAIRED_METRICS}
        for m in methods
    }


def paired_block(
    instances: Sequence[InstanceRun],
    engines: Sequence[str],
    baselines: Sequence[str],
    resamples: int,
) -> dict[str, object]:
    return {
        e: {
            b: {
                metric: paired_cell(
                    metric_series(instances, e, metric),
                    metric_series(instances, b, metric),
                    direction,
                    resamples,
                    BOOTSTRAP_SEED,
                )
                for metric, direction in PAIRED_METRICS.items()
            }
            for b in baselines
        }
        for e in engines
    }


def savings_block(
    instances: Sequence[InstanceRun], engines: Sequence[str], baselines: Sequence[str]
) -> dict[str, object]:
    block: dict[str, object] = {}
    for e in engines:
        block[e] = {}
        for b in baselines:
            rows = []
            for inst in instances:
                eng, base = inst.runs[e], inst.runs[b]
                if eng.metrics is None or base.metrics is None:
                    continue
                total_e = None if eng.costs is None else eng.costs.total_cost_cents
                total_b = None if base.costs is None else base.costs.total_cost_cents
                rows.append(
                    pairwise_savings(
                        total_e, total_b, eng.metrics.units_fulfilled, base.metrics.units_fulfilled
                    )
                )
            block[e][b] = savings_summary(rows)  # type: ignore[index]
    return block


def status_counts(instances: Sequence[InstanceRun], methods: Sequence[str]) -> dict[str, object]:
    return {
        m: dict(sorted(Counter(inst.runs[m].status for inst in instances).items())) for m in methods
    }


def runtime_block(instances: Sequence[InstanceRun], methods: Sequence[str]) -> dict[str, object]:
    return {
        m: runtime_summary([inst.runs[m].runtime_seconds_median for inst in instances])
        for m in methods
    }


def facts_summary(facts: Sequence[Mapping[str, object]]) -> dict[str, object]:
    return {
        key: summarize(
            [f[key] for f in facts if isinstance(f.get(key), int | float)]  # type: ignore[misc]
        )
        for key in FACT_SUMMARY_KEYS
    }


def point_section(
    header: Mapping[str, object],
    seeds: Sequence[int],
    facts: Sequence[Mapping[str, object]],
    instances: Sequence[InstanceRun],
    verifications: Sequence[Mapping[str, object]],
    methods: Sequence[str],
    engines: Sequence[str],
    resamples: int,
) -> dict[str, object]:
    baselines = [m for m in methods if m in BASELINE_NAMES]
    return {
        **header,
        "n_instances": len(instances),
        "seeds": list(seeds),
        "facts_summary": facts_summary(facts),
        "instances_with_transfers_costlier_than_offers": sum(
            1 for f in facts if f.get("transfers_costlier_than_offers") is True
        ),
        "status_counts": status_counts(instances, methods),
        "aggregates": aggregates(instances, methods),
        "paired": paired_block(instances, engines, baselines, resamples),
        "savings_vs_baseline": savings_block(instances, engines, baselines),
        "runtime_seconds": runtime_block(instances, methods),
        "per_instance": [
            instance_row(seed, f, inst, v)
            for seed, f, inst, v in zip(seeds, facts, instances, verifications, strict=True)
        ],
    }
