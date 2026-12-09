"""Verdict summary over the synthetic sweeps (pooled and per grid point), computed in code.

Pooled: every unique synthetic instance of sweeps 1-3 once (the base-regime instance appears in
all three sweeps and is counted once, by its constraint digest). Per grid point: how many of the
grid points give each verdict label (the CI rule is in stats.verdict).
Pooling mixes regimes on purpose to give one overall number; the per-sweep tables show where it
changes. It never mixes real data with synthetic data.
"""

from collections import Counter
from collections.abc import Sequence

from app.optimization.baselines.metrics import Number
from app.optimization.sweeps.costs import pairwise_savings
from app.optimization.sweeps.grids import BOOTSTRAP_SEED, PAIRED_METRICS, VERDICT_METRICS
from app.optimization.sweeps.methods import BASELINE_NAMES, ENGINE_NAMES
from app.optimization.sweeps.stats import paired_cell, savings_summary
from app.optimization.sweeps.sweeps import PooledInstance, SweepOutput

VERDICT_LABELS: tuple[str, ...] = ("improves", "tie", "inconclusive", "loses", "not_comparable")


def unique_instances(outputs: Sequence[SweepOutput]) -> tuple[list[PooledInstance], int]:
    """Instances in order, each digest once; also how many duplicates were dropped."""
    seen: set[str] = set()
    unique: list[PooledInstance] = []
    dropped = 0
    for output in outputs:
        for instance in output.pooled:
            if instance.digest in seen:
                dropped += 1
                continue
            seen.add(instance.digest)
            unique.append(instance)
    return unique, dropped


def _series(instances: Sequence[PooledInstance], method: str, metric: str) -> list[Number]:
    return [i.values[method][metric] for i in instances]


def _pooled_savings(
    instances: Sequence[PooledInstance], engine: str, baseline: str
) -> dict[str, object]:
    rows = []
    for inst in instances:
        e, b = inst.values[engine], inst.values[baseline]
        if e["units_fulfilled"] is None or b["units_fulfilled"] is None:
            continue
        rows.append(
            pairwise_savings(
                _int_or_none(e["total_cost_cents"]),
                _int_or_none(b["total_cost_cents"]),
                int(str(e["units_fulfilled"])),
                int(str(b["units_fulfilled"])),
            )
        )
    return savings_summary(rows)


def _int_or_none(value: Number) -> int | None:
    return None if value is None else int(str(value))


def _grid_point_tally(
    sweep_outputs: Sequence[SweepOutput], engine: str, baseline: str, metric: str
) -> dict[str, int]:
    labels: Counter[str] = Counter()
    for output in sweep_outputs:
        for point in output.sections["points"]:  # type: ignore[attr-defined]
            labels[point["paired"][engine][baseline][metric]["verdict"]] += 1
    return {label: labels.get(label, 0) for label in VERDICT_LABELS}


def verdict_summary(sweep_outputs: Sequence[SweepOutput], resamples: int) -> dict[str, object]:
    pooled, dropped = unique_instances(sweep_outputs)
    cells: dict[str, object] = {}
    savings: dict[str, object] = {}
    tallies: dict[str, object] = {}
    for engine in ENGINE_NAMES:
        cells[engine], savings[engine], tallies[engine] = {}, {}, {}
        for baseline in BASELINE_NAMES:
            cells[engine][baseline] = {  # type: ignore[index]
                metric: paired_cell(
                    _series(pooled, engine, metric),
                    _series(pooled, baseline, metric),
                    PAIRED_METRICS[metric],
                    resamples,
                    BOOTSTRAP_SEED,
                )
                for metric in VERDICT_METRICS
            }
            savings[engine][baseline] = _pooled_savings(pooled, engine, baseline)  # type: ignore[index]
            tallies[engine][baseline] = {  # type: ignore[index]
                metric: _grid_point_tally(sweep_outputs, engine, baseline, metric)
                for metric in VERDICT_METRICS
            }
    return {
        "data_kind": "synthetic",
        "label": "SYNTHETIC (generated, not real data, not real prices)",
        "n_unique_instances": len(pooled),
        "n_duplicate_instances_dropped": dropped,
        "n_grid_points": sum(len(o.sections["points"]) for o in sweep_outputs),  # type: ignore[misc,arg-type]
        "engines": list(ENGINE_NAMES),
        "baselines": list(BASELINE_NAMES),
        "metrics": list(VERDICT_METRICS),
        "pooled": cells,
        "pooled_savings_vs_baseline": savings,
        "grid_point_verdicts": tallies,
    }
