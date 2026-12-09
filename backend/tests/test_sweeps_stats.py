"""Aggregation, paired comparison and the bootstrap CI (small known samples)."""

import random
from fractions import Fraction

from app.optimization.sweeps.stats import (
    bootstrap_ci,
    number,
    paired_cell,
    savings_summary,
    summarize,
    verdict,
)

SAMPLE = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]


def test_number_keeps_integers_and_rounds_fractions_to_four_places() -> None:
    assert number(Fraction(7, 1)) == 7
    assert isinstance(number(Fraction(7, 1)), int)
    assert number(Fraction(1, 3)) == 0.3333
    assert number(None) is None
    assert number(0.773512) == 0.7735


def test_summarize_reports_mean_median_min_max_over_non_none_values() -> None:
    stats = summarize([1, 2, 3, 10, None])

    assert stats == {"n": 4, "n_none": 1, "mean": 4, "median": 2.5, "min": 1, "max": 10}


def test_summarize_of_only_none_is_all_none_not_zero() -> None:
    stats = summarize([None, None])

    assert stats == {"n": 0, "n_none": 2, "mean": None, "median": None, "min": None, "max": None}


def test_bootstrap_ci_is_deterministic_and_brackets_the_mean() -> None:
    first = bootstrap_ci(SAMPLE, resamples=2_000, seed=123)
    second = bootstrap_ci(SAMPLE, resamples=2_000, seed=123)

    assert first == second
    low, high = first
    assert low < 5.5 < high
    assert 3.5 < low and high < 7.5  # a sane width for n=10, sd about 3


def test_bootstrap_ci_matches_an_independent_percentile_computation() -> None:
    rng = random.Random(123)
    means = sorted(sum(rng.choices(SAMPLE, k=10)) / 10 for _ in range(2_000))

    low, high = bootstrap_ci(SAMPLE, resamples=2_000, seed=123)

    assert (low, high) == (means[50], means[1_949])


def test_bootstrap_ci_of_identical_values_is_that_value() -> None:
    assert bootstrap_ci([2.0, 2.0, 2.0], resamples=500, seed=1) == (2.0, 2.0)


def test_paired_cell_counts_wins_ties_losses_and_not_comparable() -> None:
    engine = [5, 3, 3, None, 9]
    baseline = [4, 3, 8, 1, 2]

    cell = paired_cell(engine, baseline, "higher", resamples=200, seed=7)

    assert (cell["win"], cell["tie"], cell["loss"], cell["not_comparable"]) == (2, 1, 1, 1)
    assert cell["n_paired"] == 4
    assert cell["mean_paired_difference"] == (1 + 0 - 5 + 7) / 4
    assert cell["direction"] == "higher"


def test_paired_cell_lower_is_better_flips_wins_and_losses() -> None:
    cell = paired_cell([1, 2], [5, 1], "lower", resamples=100, seed=7)

    assert (cell["win"], cell["loss"]) == (1, 1)


def test_paired_cell_never_turns_none_into_zero() -> None:
    cell = paired_cell([None, None], [None, None], "lower", resamples=50, seed=7)

    assert cell["tie"] == 2
    assert cell["n_paired"] == 0
    assert cell["mean_paired_difference"] is None
    assert cell["ci95_low"] is None and cell["verdict"] == "not_comparable"


def test_verdict_uses_the_interval_and_the_direction() -> None:
    assert verdict("higher", 1, 0.5, 2.0) == "improves"
    assert verdict("higher", 1, -2.0, -0.5) == "loses"
    assert verdict("higher", 1, -1.0, 2.0) == "inconclusive"
    assert verdict("lower", 1, -2.0, -0.5) == "improves"
    assert verdict("lower", 1, 0.5, 2.0) == "loses"
    assert verdict("lower", 0, None, None) == "not_comparable"
    assert verdict("lower", 3, 0.0, 0.0, all_zero=True) == "tie"


def test_savings_summary_separates_like_for_like_from_not_like_for_like() -> None:
    rows: list[dict[str, object]] = [
        {"savings_vs_baseline_cents": 100, "units_difference": 0, "like_for_like": True},
        {"savings_vs_baseline_cents": 300, "units_difference": 0, "like_for_like": True},
        {"savings_vs_baseline_cents": 1_000, "units_difference": -10, "like_for_like": False},
        {"savings_vs_baseline_cents": None, "units_difference": 0, "like_for_like": True},
    ]

    summary = savings_summary(rows)

    assert summary["n_like_for_like"] == 3
    assert summary["n_savings_none"] == 1
    assert summary["mean_savings_like_for_like_cents"] == 200
    assert summary["n_not_like_for_like"] == 1
    assert summary["mean_savings_not_like_for_like_cents"] == 1_000
    assert summary["mean_units_difference_not_like_for_like"] == -10
    assert "NOT like-for-like" in str(summary["flag"])
