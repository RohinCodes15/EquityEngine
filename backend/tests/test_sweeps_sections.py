"""Sweep sections, the pooled verdict summary and the fairness-weights trade-off (SYNTHETIC)."""

import json

import pytest
from sweeps_helpers import MICRO_PLAN, micro_report_text

from app.optimization.sweeps.grids import PRIORITY_PERMUTATIONS, WEIGHT_FULFILLMENT
from app.optimization.sweeps.methods import (
    BASELINE_NAMES,
    ENGINE_NAMES,
    fairness_sweep_specs,
)

VERDICT_LABELS = {"improves", "tie", "inconclusive", "loses", "not_comparable"}
POOLED_SWEEPS = ("budget", "supply", "transport")


@pytest.fixture(scope="module")
def report() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(micro_report_text())
    return loaded


def test_each_grid_point_records_its_seeds_and_instance_count(report: dict[str, object]) -> None:
    sweeps = report["synthetic_sweeps"]
    assert isinstance(sweeps, dict)
    grids = {
        "budget": MICRO_PLAN.budget_grid_bps,
        "supply": MICRO_PLAN.supply_grid_bps,
        "transport": MICRO_PLAN.transfer_grid_bps,
    }

    for name, grid in grids.items():
        points = sweeps[name]["points"]
        assert [p["value_bps"] for p in points] == list(grid)
        for point in points:
            assert point["seeds"] == list(MICRO_PLAN.sweep_seeds)
            assert point["n_instances"] == len(MICRO_PLAN.sweep_seeds)
            assert len(point["per_instance"]) == point["n_instances"]


def test_every_method_runs_on_every_instance_of_a_point(report: dict[str, object]) -> None:
    point = report["synthetic_sweeps"]["budget"]["points"][0]  # type: ignore[index]

    for inst in point["per_instance"]:
        assert set(inst["runs"]) == {*BASELINE_NAMES, *ENGINE_NAMES}


def test_aggregates_give_mean_median_min_max_per_method(report: dict[str, object]) -> None:
    point = report["synthetic_sweeps"]["supply"]["points"][0]  # type: ignore[index]

    stat = point["aggregates"]["fcfs"]["units_fulfilled"]

    assert {"mean", "median", "min", "max", "n"} <= set(stat)
    assert stat["min"] <= stat["median"] <= stat["max"]
    assert stat["min"] <= stat["mean"] <= stat["max"]


def test_paired_cells_state_direction_and_counts_add_up(report: dict[str, object]) -> None:
    point = report["synthetic_sweeps"]["budget"]["points"][0]  # type: ignore[index]

    for engine in ENGINE_NAMES:
        for baseline in BASELINE_NAMES:
            for cell in point["paired"][engine][baseline].values():
                assert cell["direction"] in {"higher", "lower"}
                assert (
                    cell["win"] + cell["tie"] + cell["loss"] + cell["not_comparable"]
                    == (point["n_instances"])
                )
                assert cell["verdict"] in VERDICT_LABELS


def test_pooled_verdict_counts_each_instance_digest_once(report: dict[str, object]) -> None:
    verdict = report["verdict_summary"]
    assert isinstance(verdict, dict)
    sweeps = report["synthetic_sweeps"]
    assert isinstance(sweeps, dict)
    total = sum(p["n_instances"] for n in POOLED_SWEEPS for p in sweeps[n]["points"])

    assert verdict["n_unique_instances"] + verdict["n_duplicate_instances_dropped"] == total
    assert verdict["n_duplicate_instances_dropped"] == len(MICRO_PLAN.sweep_seeds)
    digests = [
        inst["instance_digest"]
        for n in POOLED_SWEEPS
        for p in sweeps[n]["points"]
        for inst in p["per_instance"]
    ]
    assert len(set(digests)) == verdict["n_unique_instances"]


def test_pooled_verdict_tallies_cover_every_grid_point(report: dict[str, object]) -> None:
    verdict = report["verdict_summary"]
    assert isinstance(verdict, dict)

    for engine in ENGINE_NAMES:
        for baseline in BASELINE_NAMES:
            for tally in verdict["grid_point_verdicts"][engine][baseline].values():
                assert set(tally) == VERDICT_LABELS
                assert sum(tally.values()) == verdict["n_grid_points"]


def test_pooled_savings_flags_differing_units_as_not_like_for_like(
    report: dict[str, object],
) -> None:
    verdict = report["verdict_summary"]
    assert isinstance(verdict, dict)

    for engine in ENGINE_NAMES:
        for summary in verdict["pooled_savings_vs_baseline"][engine].values():
            assert {"n_like_for_like", "n_not_like_for_like", "flag"} <= set(summary)
            if summary["n_not_like_for_like"]:
                assert "NOT like-for-like" in summary["flag"]


def test_fairness_sweep_has_baselines_once_and_all_engine_variants(
    report: dict[str, object],
) -> None:
    point = report["synthetic_sweeps"]["fairness_weights"]["points"][0]  # type: ignore[index]
    specs = fairness_sweep_specs(MICRO_PLAN)

    assert len(point["tradeoff_curve"]) == len(MICRO_PLAN.weight_cost_grid) * len(
        MICRO_PLAN.weight_fairness_grid
    ) + len(PRIORITY_PERMUTATIONS)
    assert [r["method"] for r in point["reference_baselines"]] == list(BASELINE_NAMES)
    for inst in point["per_instance"]:
        assert set(inst["runs"]) == {s.name for s in specs}
    assert point["w_fulfillment"] == WEIGHT_FULFILLMENT


def test_fairness_sweep_records_the_exchange_rate_warning_for_weighted_configs(
    report: dict[str, object],
) -> None:
    point = report["synthetic_sweeps"]["fairness_weights"]["points"][0]  # type: ignore[index]
    notes = point["weighted_mode_notes"]

    assert notes
    for name, entry in notes.items():
        assert name.startswith("weighted_c")
        assert entry["exchange_rate_warning"].startswith("Weights imply an exchange rate")
        assert entry["instances_with_exchange_rate_warning"] == len(MICRO_PLAN.fairness_seeds)


def test_tradeoff_rows_carry_the_weights_or_priority(report: dict[str, object]) -> None:
    point = report["synthetic_sweeps"]["fairness_weights"]["points"][0]  # type: ignore[index]

    for row in point["tradeoff_curve"]:
        assert row["kind"] == "engine"
        if row["mode"] == "weighted":
            assert row["w_fulfillment"] == WEIGHT_FULFILLMENT
            assert {"w_cost", "w_fairness"} <= set(row)
        else:
            assert sorted(row["priority"]) == ["cost", "fairness", "fulfillment"]


def test_staged_priority_permutations_are_six_distinct_orders() -> None:
    assert len(set(PRIORITY_PERMUTATIONS)) == len(PRIORITY_PERMUTATIONS) == 6
    assert all(sorted(p) == ["cost", "fairness", "fulfillment"] for p in PRIORITY_PERMUTATIONS)
