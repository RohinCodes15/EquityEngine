"""Real-data and what-if sections: no costs invented, labels kept apart from SYNTHETIC."""

import pytest
from sweeps_helpers import MICRO_PLAN, real_stand_in

from app.optimization.baselines.benchmark import RealScenarioInput
from app.optimization.sweeps.instances import SYNTHETIC_LABEL
from app.optimization.sweeps.methods import CORE_SPECS, fairness_sweep_specs
from app.optimization.sweeps.real_data import (
    REAL_COST_REASON,
    REAL_LABEL,
    WHATIF_LABEL,
    RealOutput,
    run_historical,
    run_whatif,
    scaled_problem,
    whatif_points,
)

STAND_IN_LOT_UNITS = 20
STAND_IN_DEMAND_UNITS = 28


def numeric_values_under_money_keys(node: object, path: str = "") -> list[str]:
    """Paths of numeric leaves whose key mentions cost or savings (None is allowed)."""
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}/{key}"
            counter = str(key).startswith("instances_with_")  # counts of warnings, not money
            money = ("cost" in str(key) or "savings" in str(key)) and not counter
            numeric = isinstance(value, int | float) and not isinstance(value, bool)
            if money and numeric:
                found.append(here)
            found += numeric_values_under_money_keys(value, here)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            found += numeric_values_under_money_keys(value, f"{path}[{i}]")
    return found


@pytest.fixture(scope="module")
def item() -> RealScenarioInput:
    return real_stand_in()


@pytest.fixture(scope="module")
def historical(item: RealScenarioInput) -> RealOutput:
    return run_historical(MICRO_PLAN, item)


@pytest.fixture(scope="module")
def whatif(item: RealScenarioInput) -> RealOutput:
    return run_whatif(MICRO_PLAN, item)


def test_historical_runs_every_method_of_the_fairness_grid(historical: RealOutput) -> None:
    runs = historical.section["runs"]
    assert isinstance(runs, dict)

    assert set(runs) == {s.name for s in fairness_sweep_specs(MICRO_PLAN)}
    assert historical.section["data_kind"] == "real"
    assert historical.section["label"] == REAL_LABEL


def test_historical_never_reports_a_cost_or_savings_number(historical: RealOutput) -> None:
    assert numeric_values_under_money_keys(historical.section) == []
    runs = historical.section["runs"]
    assert isinstance(runs, dict)
    for run in runs.values():
        block = run["cost_and_savings"]
        assert block["computable"] is False
        assert block["reason"] == REAL_COST_REASON
        assert block["total_cost_cents"] is None
        assert block["savings_vs_all_purchase_cents"] is None
    assert historical.section["cost_data_available"] is False


def test_historical_constraints_identical_and_no_violations(historical: RealOutput) -> None:
    assert historical.section["constraints_identical"] is True
    assert all(v["constraints_identical"] for v in historical.verifications)
    runs = historical.section["runs"]
    assert isinstance(runs, dict)
    assert all(r["violation_count"] == 0 for r in runs.values())
    assert [f for f in historical.failures if f.category == "integrity"] == []


def test_historical_scope_names_are_real_data(historical: RealOutput) -> None:
    assert all(f.scope.startswith("real_data:") for f in historical.failures)


def test_historical_has_no_synthetic_label(historical: RealOutput) -> None:
    assert SYNTHETIC_LABEL not in str(historical.section)
    assert "seed" not in historical.section


def test_whatif_is_labelled_and_never_reports_cost(whatif: RealOutput) -> None:
    assert whatif.section["label"] == WHATIF_LABEL
    assert "NOT real supply" in WHATIF_LABEL
    assert whatif.section["data_kind"] == "what_if_derived_from_real_demand"
    assert numeric_values_under_money_keys(whatif.section) == []
    assert SYNTHETIC_LABEL not in str(whatif.section)


def test_whatif_real_point_uses_the_actual_lot_quantity(
    whatif: RealOutput, item: RealScenarioInput
) -> None:
    points = whatif.section["points"]
    assert isinstance(points, list)

    assert [p["point"] for p in points] == ["real_value", "percent_50", "percent_100"]
    assert points[0]["is_real_value"] is True
    assert points[0]["lot_units"] == item.problem.lots[0].quantity == STAND_IN_LOT_UNITS
    assert [p["lot_units"] for p in points[1:]] == [14, 28]
    assert all(p["is_real_value"] is False for p in points[1:])


def test_whatif_supply_share_is_exact_integer_bps(whatif: RealOutput) -> None:
    points = whatif.section["points"]
    assert isinstance(points, list)

    assert [p["supply_bps_of_candidate_demand"] for p in points] == [7_142, 5_000, 10_000]


def test_whatif_points_run_all_core_methods_with_identical_constraints(whatif: RealOutput) -> None:
    points = whatif.section["points"]
    assert isinstance(points, list)

    for point in points:
        assert set(point["runs"]) == {s.name for s in CORE_SPECS}
        assert point["constraints_identical"] is True
    assert whatif.method_runs == len(points) * len(CORE_SPECS)


def test_whatif_full_supply_fulfils_all_demand(whatif: RealOutput) -> None:
    points = whatif.section["points"]
    assert isinstance(points, list)
    full = points[-1]

    for name in ("fcfs", "engine_default", "engine_fulfillment_first"):
        assert full["runs"][name]["metrics"]["units_fulfilled"] == STAND_IN_DEMAND_UNITS


def test_scaled_problem_changes_only_the_lot_quantity(item: RealScenarioInput) -> None:
    scaled = scaled_problem(item.problem, 5)

    assert scaled.lots[0].quantity == 5
    assert scaled.lots[0].lot_id == item.problem.lots[0].lot_id
    assert scaled.requests == item.problem.requests
    assert scaled.pairs == item.problem.pairs
    assert item.problem.lots[0].quantity == STAND_IN_LOT_UNITS


def test_scaled_problem_needs_exactly_one_lot() -> None:
    from optimization_helpers import lot, pair, problem, request

    two_lots = problem(
        lots=[lot("L1", 5), lot("L2", 5)],
        requests=[request("r1", "A", 4)],
        pairs=[pair("L1", "r1")],
    )

    with pytest.raises(ValueError, match="exactly one lot"):
        scaled_problem(two_lots, 3)


def test_whatif_points_start_with_the_real_value(item: RealScenarioInput) -> None:
    points = whatif_points(item.problem, item.scenario, (2, 5))

    assert points[0] == ("real_value", STAND_IN_LOT_UNITS, True)
    assert points[1:] == [("percent_2", 0, False), ("percent_5", 1, False)]
