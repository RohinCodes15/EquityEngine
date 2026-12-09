"""Summaries, paired comparisons and the percentile bootstrap (stdlib only).

Rules fixed before any run:
- None is never turned into 0: it is counted in n_none / not_comparable and left out of means.
- Exact Fractions are used for means; non-integral numbers are rounded to DECIMAL_PLACES places.
- The bootstrap resamples the paired differences with replacement, RESAMPLES times, using a fresh
  random.Random(seed) per call; the 95% interval is the 2.5th and 97.5th percentile of the
  resampled means (index floor(0.025*B) and ceil(0.975*B)-1 of the sorted means).
- n per grid point is 10 (small): a CI describes these seeds, not a population.
"""

import random
import statistics
from collections.abc import Mapping, Sequence
from fractions import Fraction

from app.optimization.baselines.aggregate import compare
from app.optimization.baselines.metrics import Number
from app.optimization.sweeps.costs import NOT_LIKE_FOR_LIKE
from app.optimization.sweeps.grids import (
    CI_LOWER_QUANTILE_BPS,
    CI_UPPER_QUANTILE_BPS,
    DECIMAL_PLACES,
    Direction,
)

BPS = 10_000
RUNTIME_DIGITS = 6


def to_fraction(value: float | Fraction) -> Fraction:
    """Exact value; floats go through their shortest decimal text (Jain is rounded to 6 places)."""
    if isinstance(value, float):
        return Fraction(repr(value))
    return Fraction(value)


def number(value: Number) -> int | float | None:
    """int when integral, else the value rounded to DECIMAL_PLACES places; None stays None."""
    if value is None:
        return None
    fraction = to_fraction(value)
    if fraction.denominator == 1:
        return int(fraction)
    return round(float(fraction), DECIMAL_PLACES)


def summarize(values: Sequence[Number]) -> dict[str, object]:
    """n, n_none, mean, median, min, max over the non-None values."""
    present = [to_fraction(v) for v in values if v is not None]
    stats: dict[str, object] = {"n": len(present), "n_none": len(values) - len(present)}
    if not present:
        return {**stats, "mean": None, "median": None, "min": None, "max": None}
    ordered = sorted(present)
    middle = len(ordered) // 2
    median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {
        **stats,
        "mean": number(sum(present, Fraction(0)) / len(present)),
        "median": number(median),
        "min": number(ordered[0]),
        "max": number(ordered[-1]),
    }


def bootstrap_ci(diffs: Sequence[float], resamples: int, seed: int) -> tuple[float, float]:
    """Percentile bootstrap interval of the mean of `diffs` (fresh Random(seed) per call)."""
    if not diffs:
        raise ValueError("bootstrap needs at least one paired difference")
    if len(set(diffs)) == 1:
        return diffs[0], diffs[0]
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(resamples))
    low = means[resamples * CI_LOWER_QUANTILE_BPS // BPS]
    high = means[max(resamples * CI_UPPER_QUANTILE_BPS // BPS - 1, 0)]
    return low, high


def verdict(
    direction: Direction,
    n_paired: int,
    low: float | None,
    high: float | None,
    all_zero: bool = False,
) -> str:
    """improves / loses when the 95% interval excludes 0 in the metric's direction."""
    if n_paired == 0 or low is None or high is None:
        return "not_comparable"
    if all_zero:
        return "tie"
    if direction == "higher":
        return "improves" if low > 0 else "loses" if high < 0 else "inconclusive"
    return "improves" if high < 0 else "loses" if low > 0 else "inconclusive"


def paired_cell(
    engine: Sequence[Number],
    baseline: Sequence[Number],
    direction: Direction,
    resamples: int,
    seed: int,
) -> dict[str, object]:
    """Win/tie/loss counts and the paired difference (engine - baseline) with its 95% CI."""
    if len(engine) != len(baseline):
        raise ValueError("engine and baseline need the same number of instances")
    counts = {"win": 0, "tie": 0, "loss": 0, "not_comparable": 0}
    diffs: list[Fraction] = []
    for e, b in zip(engine, baseline, strict=True):
        counts[compare(e, b, direction)] += 1
        if e is not None and b is not None:
            diffs.append(to_fraction(e) - to_fraction(b))
    cell: dict[str, object] = {"direction": direction, **counts, "n_paired": len(diffs)}
    if not diffs:
        return {
            **cell,
            "mean_paired_difference": None,
            "ci95_low": None,
            "ci95_high": None,
            "verdict": "not_comparable",
        }
    low, high = bootstrap_ci([float(d) for d in diffs], resamples, seed)
    low_n, high_n = number(low), number(high)
    return {
        **cell,
        "mean_paired_difference": number(sum(diffs, Fraction(0)) / len(diffs)),
        "ci95_low": low_n,
        "ci95_high": high_n,
        "verdict": verdict(
            direction,
            len(diffs),
            None if low_n is None else float(low_n),
            None if high_n is None else float(high_n),
            all_zero=all(d == 0 for d in diffs),
        ),
    }


def _mean_of(values: Sequence[int]) -> int | float | None:
    if not values:
        return None
    return number(Fraction(sum(values), len(values)))


def savings_summary(rows: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Pairwise savings vs a baseline, split by like-for-like (equal units) and not."""
    like = [r for r in rows if r["like_for_like"]]
    other = [r for r in rows if not r["like_for_like"]]

    def known(selected: Sequence[Mapping[str, object]]) -> list[int]:
        return [
            int(str(r["savings_vs_baseline_cents"]))
            for r in selected
            if r["savings_vs_baseline_cents"] is not None
        ]

    return {
        "n_like_for_like": len(like),
        "mean_savings_like_for_like_cents": _mean_of(known(like)),
        "n_not_like_for_like": len(other),
        "mean_savings_not_like_for_like_cents": _mean_of(known(other)),
        "mean_units_difference_not_like_for_like": _mean_of(
            [int(str(r["units_difference"])) for r in other]
        ),
        "n_savings_none": sum(1 for r in rows if r["savings_vs_baseline_cents"] is None),
        "flag": NOT_LIKE_FOR_LIKE,
    }


def runtime_summary(values: Sequence[float]) -> dict[str, object]:
    """Wall-clock seconds (floats by nature). Lives under a runtime-prefixed parent key."""
    return {
        "n": len(values),
        "median": round(statistics.median(values), RUNTIME_DIGITS),
        "mean": round(sum(values) / len(values), RUNTIME_DIGITS),
        "min": min(values),
        "max": max(values),
    }
