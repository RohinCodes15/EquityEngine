"""Per-metric aggregates and engine-versus-baseline win/tie/loss counts.

Metric directions are fixed here, before any result exists. None is never turned into 0: it is
counted in n_none and left out of the statistics, and a one-sided None is "not_comparable".
Runtime is aggregated separately and never enters win/tie/loss (it is not deterministic).
"""

from collections.abc import Sequence
from fractions import Fraction
from typing import Literal

from app.optimization.baselines.metrics import JAIN_DIGITS, Metrics, Number, exact_json

Direction = Literal["higher", "lower"]
Comparison = Literal["win", "tie", "loss", "not_comparable"]

METRIC_DIRECTIONS: dict[str, Direction] = {
    "units_fulfilled": "higher",
    "fulfillment_bps": "higher",
    "min_fairness_bps": "higher",
    "min_group_pct_of_demand": "higher",
    "jain_index": "higher",
    "groups_with_zero_fulfillment": "lower",
    "number_of_shipments": "lower",
    "purchase_decisions": "lower",
    "inventory_unused_units": "lower",
    "units_with_unknown_cost": "lower",
    "transfer_cost_cents": "lower",
    "procurement_cost_cents": "lower",
    "cost_per_fulfilled_unit_cents": "lower",
}
COMPARISONS: tuple[Comparison, ...] = ("win", "tie", "loss", "not_comparable")
DECIMAL_PLACES = 4


def _decimal_text(value: Fraction, places: int = DECIMAL_PLACES) -> str:
    scaled = round(value * 10**places)
    whole, part = divmod(abs(scaled), 10**places)
    sign = "-" if scaled < 0 else ""
    return f"{sign}{whole}.{part:0{places}d}"


def aggregate_metric(values: Sequence[Number]) -> dict[str, object]:
    """n, n_none, mean, min, max over the non-None values (exact unless the values are floats)."""
    present = [v for v in values if v is not None]
    stats: dict[str, object] = {"n": len(present), "n_none": len(values) - len(present)}
    if not present:
        return {**stats, "mean": None, "mean_decimal": None, "min": None, "max": None}
    if any(isinstance(v, float) for v in present):
        floats = [float(v) for v in present]
        return {
            **stats,
            "mean": round(sum(floats) / len(floats), JAIN_DIGITS),
            "min": min(floats),
            "max": max(floats),
        }
    exact = [Fraction(v) for v in present]
    mean = sum(exact, Fraction(0)) / len(exact)
    return {
        **stats,
        "mean": exact_json(mean),
        "mean_decimal": _decimal_text(mean),
        "min": exact_json(min(exact)),
        "max": exact_json(max(exact)),
    }


def aggregate_runtime(values: Sequence[float]) -> dict[str, object]:
    """Wall-clock seconds are floats by nature; this is the only place they are aggregated."""
    return {
        "n": len(values),
        "mean": round(sum(values) / len(values), 6),
        "min": min(values),
        "max": max(values),
    }


def compare(engine: Number, baseline: Number, direction: Direction) -> Comparison:
    if engine is None and baseline is None:
        return "tie"
    if engine is None or baseline is None:
        return "not_comparable"
    if engine == baseline:
        return "tie"
    engine_larger = Fraction(engine) > Fraction(baseline)
    return "win" if engine_larger == (direction == "higher") else "loss"


def win_tie_loss(
    engine: Sequence[Metrics], baseline: Sequence[Metrics]
) -> dict[str, dict[str, int]]:
    """Per metric: instances where the engine config beat, tied, lost to or could not be
    compared with the baseline."""
    if len(engine) != len(baseline):
        raise ValueError("engine and baseline need the same number of instances")
    result: dict[str, dict[str, int]] = {}
    for name, direction in METRIC_DIRECTIONS.items():
        counts: dict[str, int] = {outcome: 0 for outcome in COMPARISONS}
        for e, b in zip(engine, baseline, strict=True):
            counts[compare(getattr(e, name), getattr(b, name), direction)] += 1
        result[name] = counts
    return result


def baseline_beats_engine(
    engine_name: str, baseline_name: str, counts: dict[str, dict[str, int]]
) -> list[dict[str, object]]:
    """Mechanically list every metric where the baseline was better on at least one instance."""
    return [
        {
            "engine_config": engine_name,
            "baseline": baseline_name,
            "metric": metric,
            "direction": METRIC_DIRECTIONS[metric],
            **per_metric,
        }
        for metric, per_metric in counts.items()
        if per_metric["loss"] > 0
    ]
