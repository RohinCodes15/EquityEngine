"""Aggregation and win/tie/loss counting: exact arithmetic, None never turned into 0."""

from dataclasses import replace
from fractions import Fraction

import pytest
from optimization_helpers import lot, pair, problem, request

from app.optimization.baselines.aggregate import (
    METRIC_DIRECTIONS,
    aggregate_metric,
    aggregate_runtime,
    baseline_beats_engine,
    compare,
    win_tie_loss,
)
from app.optimization.baselines.evaluation import evaluate
from app.optimization.baselines.metrics import METRIC_FIELDS, Metrics
from app.optimization.prepare import prepare


def base_metrics() -> Metrics:
    prob = problem(
        lots=[lot("L1", 4)], requests=[request("r", "A", 4)], pairs=[pair("L1", "r", cost=5)]
    )
    evaluation = evaluate(prepare(prob, "current"), [])
    assert evaluation.metrics is not None
    return evaluation.metrics


def test_every_directed_metric_is_a_real_metric_field_and_runtime_is_excluded() -> None:
    assert set(METRIC_DIRECTIONS) <= set(METRIC_FIELDS)
    assert not any("runtime" in name for name in METRIC_DIRECTIONS)
    assert set(METRIC_DIRECTIONS.values()) == {"higher", "lower"}
    assert METRIC_DIRECTIONS["units_fulfilled"] == "higher"
    assert METRIC_DIRECTIONS["groups_with_zero_fulfillment"] == "lower"


def test_aggregate_of_integers_is_exact() -> None:
    result = aggregate_metric([1, 2, 6])

    assert result == {
        "n": 3,
        "n_none": 0,
        "mean": 3,
        "mean_decimal": "3.0000",
        "min": 1,
        "max": 6,
    }


def test_aggregate_keeps_fractions_exact_and_excludes_none_instead_of_zeroing_it() -> None:
    result = aggregate_metric([Fraction(1, 2), None, 1])

    assert result["n"] == 2 and result["n_none"] == 1
    assert result["mean"] == "3/4"
    assert result["mean_decimal"] == "0.7500"
    assert result["min"] == "1/2" and result["max"] == 1


def test_aggregate_of_only_none_has_no_statistics() -> None:
    result = aggregate_metric([None, None])

    assert result == {
        "n": 0,
        "n_none": 2,
        "mean": None,
        "mean_decimal": None,
        "min": None,
        "max": None,
    }


def test_aggregate_of_floats_rounds_to_six_places() -> None:
    result = aggregate_metric([0.5, 0.25, 0.333333])

    assert result["mean"] == 0.361111
    assert result["min"] == 0.25 and result["max"] == 0.5
    assert "mean_decimal" not in result


def test_runtime_aggregate_uses_a_runtime_named_key_only() -> None:
    result = aggregate_runtime([0.5, 1.5])

    assert result == {"n": 2, "mean": 1.0, "min": 0.5, "max": 1.5}


@pytest.mark.parametrize(
    ("engine", "baseline", "direction", "expected"),
    [
        (10, 5, "higher", "win"),
        (5, 5, "higher", "tie"),
        (4, 5, "higher", "loss"),
        (3, 5, "lower", "win"),
        (5, 5, "lower", "tie"),
        (6, 5, "lower", "loss"),
        (None, None, "higher", "tie"),
        (None, 5, "higher", "not_comparable"),
        (5, None, "lower", "not_comparable"),
        (Fraction(1, 3), Fraction(1, 2), "lower", "win"),
        (0.5, 0.5, "higher", "tie"),
    ],
)
def test_compare_respects_direction_and_none(
    engine: object, baseline: object, direction: str, expected: str
) -> None:
    assert compare(engine, baseline, direction) == expected  # type: ignore[arg-type]


def test_win_tie_loss_counts_every_directed_metric() -> None:
    base = base_metrics()
    engine = [
        replace(base, units_fulfilled=10, groups_with_zero_fulfillment=0),
        replace(base, units_fulfilled=5, groups_with_zero_fulfillment=2),
        replace(base, units_fulfilled=7, groups_with_zero_fulfillment=1),
    ]
    baseline = [
        replace(base, units_fulfilled=8, groups_with_zero_fulfillment=1),
        replace(base, units_fulfilled=5, groups_with_zero_fulfillment=1),
        replace(base, units_fulfilled=9, groups_with_zero_fulfillment=1),
    ]

    counts = win_tie_loss(engine, baseline)

    assert set(counts) == set(METRIC_DIRECTIONS)
    assert counts["units_fulfilled"] == {"win": 1, "tie": 1, "loss": 1, "not_comparable": 0}
    assert counts["groups_with_zero_fulfillment"] == {
        "win": 1,
        "tie": 1,
        "loss": 1,
        "not_comparable": 0,
    }


def test_win_tie_loss_needs_equal_length_lists() -> None:
    with pytest.raises(ValueError, match="same number"):
        win_tie_loss([base_metrics()], [])


def test_baseline_beats_engine_lists_only_metrics_with_a_loss_in_count_order() -> None:
    counts = {
        "units_fulfilled": {"win": 2, "tie": 0, "loss": 1, "not_comparable": 0},
        "fulfillment_bps": {"win": 3, "tie": 0, "loss": 0, "not_comparable": 0},
    }

    cases = baseline_beats_engine("engine_default", "fcfs", counts)

    assert cases == [
        {
            "engine_config": "engine_default",
            "baseline": "fcfs",
            "metric": "units_fulfilled",
            "direction": "higher",
            "win": 2,
            "tie": 0,
            "loss": 1,
            "not_comparable": 0,
        }
    ]
