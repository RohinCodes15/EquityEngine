"""Stress tests (SYNTHETIC): pre-declared degenerate expectations are checked by code."""

from collections.abc import Iterator

import pytest
from sweeps_helpers import MICRO_PLAN, small_priced_problem

from app.optimization.sweeps import stress
from app.optimization.sweeps.grids import SCALE_SIZES
from app.optimization.sweeps.instances import SYNTHETIC_LABEL
from app.optimization.sweeps.methods import CORE_SPECS, ENGINE_NAMES
from app.optimization.sweeps.runner import Timing, run_instance
from app.optimization.sweeps.stress_cases import (
    Expectation,
    StressCase,
    degenerate_cases,
    metric_equals,
    statuses_are,
)

EXPECTED_CASES = {
    "zero_supply",
    "zero_offers",
    "budget_zero",
    "all_unknown_costs_with_budget",
    "single_huge_request",
    "many_tiny_requests",
    "heavy_ties",
    "supply_exceeds_demand",
    "transfers_costlier_than_purchases",
    "fairness_floor_above_achievable",
}


@pytest.fixture(scope="module")
def degenerate_body() -> dict[str, object]:
    body, _, _, _, _ = stress.run_degenerate(MICRO_PLAN)
    return body


def test_every_declared_degenerate_case_is_present() -> None:
    names = {c.name for c in degenerate_cases()}

    assert EXPECTED_CASES <= names
    assert len(degenerate_cases()) == 12


def test_every_case_declares_at_least_one_expectation_besides_no_violations() -> None:
    for case in degenerate_cases():
        assert len(case.expectations) >= 2, case.name


def test_all_degenerate_expectations_pass(degenerate_body: dict[str, object]) -> None:
    cases = degenerate_body["cases"]
    assert isinstance(cases, list)

    failed = [
        (c["case"], e["name"], e["detail"])
        for c in cases
        for e in c["expectations"]
        if not e["passed"]
    ]

    assert failed == []
    assert degenerate_body["n_cases"] == degenerate_body["n_cases_all_expectations_passed"]


def test_degenerate_cases_are_labelled_synthetic_and_violation_free(
    degenerate_body: dict[str, object],
) -> None:
    cases = degenerate_body["cases"]
    assert isinstance(cases, list)

    assert degenerate_body["label"] == SYNTHETIC_LABEL
    assert all(c["label"] == SYNTHETIC_LABEL and c["violations_total"] == 0 for c in cases)


def test_floor_above_achievable_makes_engines_infeasible_and_baselines_not_applicable(
    degenerate_body: dict[str, object],
) -> None:
    cases = degenerate_body["cases"]
    assert isinstance(cases, list)
    case = next(c for c in cases if c["case"] == "fairness_floor_above_achievable")

    assert case["fairness_floor_bps"] is not None
    assert "not_applicable" in str(case["fairness_floor_for_baselines"])
    for name in ENGINE_NAMES:
        assert case["statuses"][name] == "INFEASIBLE"
    assert all(case["statuses"][b] == "COMPLETED" for b in ("fcfs", "cost_first"))


def test_all_unknown_costs_with_budget_gives_budget_not_evaluable(
    degenerate_body: dict[str, object],
) -> None:
    cases = degenerate_body["cases"]
    assert isinstance(cases, list)
    case = next(c for c in cases if c["case"] == "all_unknown_costs_with_budget")

    assert set(case["statuses"].values()) == {"BUDGET_NOT_EVALUABLE"}


def test_expected_failures_are_declared_not_hidden() -> None:
    _, failures, _, _, _ = stress.run_degenerate(MICRO_PLAN)

    floor = [f for f in failures if f.point == "fairness_floor_above_achievable"]
    assert {f.method for f in floor if f.rule == "engine_not_optimal"} == set(ENGINE_NAMES)
    assert all(f.expected for f in floor if f.rule == "engine_not_optimal")
    assert [f for f in failures if f.rule == "expectation_failed"] == []
    assert [f for f in failures if f.category == "integrity"] == []


def test_a_wrong_expectation_is_reported_as_a_failure_not_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wrong = Expectation(
        "deliberately_wrong", lambda inst: (False, "units were never 999 in this fixture")
    )
    case = StressCase(
        "injected",
        "fixture with one wrong expectation",
        small_priced_problem(),
        CORE_SPECS,
        (wrong, metric_equals(["fcfs"], "units_fulfilled", 20)),
    )
    monkeypatch.setattr(stress, "degenerate_cases", lambda: (case,))

    body, failures, _, _, _ = stress.run_degenerate(MICRO_PLAN)

    assert body["n_cases"] == 1
    assert body["n_cases_all_expectations_passed"] == 0
    flagged = [f for f in failures if f.rule == "expectation_failed"]
    assert len(flagged) == 1
    assert flagged[0].detail["expectation"] == "deliberately_wrong"
    assert flagged[0].category == "integrity"


def test_expectation_checks_return_false_when_the_value_differs() -> None:
    instance = run_instance(small_priced_problem(), "current", CORE_SPECS, None, Timing(1, 1))

    assert metric_equals(["fcfs"], "units_fulfilled", 20).check(instance)[0] is True
    assert metric_equals(["fcfs"], "units_fulfilled", 19).check(instance)[0] is False
    assert statuses_are({"fcfs": "INFEASIBLE"}).check(instance)[0] is False


@pytest.fixture(scope="module")
def scale_body() -> Iterator[dict[str, object]]:
    body, _, _ = stress.run_scale(MICRO_PLAN)
    yield body


def test_scale_records_size_runtime_and_engine_status(scale_body: dict[str, object]) -> None:
    sizes = scale_body["sizes"]
    assert isinstance(sizes, list)
    first = sizes[0]

    assert scale_body["label"] == SYNTHETIC_LABEL
    assert first["size"] == {"lots": 12, "requests": 40, "entities": 10}
    assert set(first["engine_limit_summary"]) == set(ENGINE_NAMES)
    for name in ENGINE_NAMES:
        summary = first["engine_limit_summary"][name]
        assert summary["n_instances"] == 1
        assert sum(summary["status_counts"].values()) == 1
        assert "instances_with_limit_hit" in summary
    assert "runtime_seconds" in first
    growth = scale_body["runtime_growth"]
    assert isinstance(growth, dict)
    assert set(growth) == {s.name for s in CORE_SPECS}


def test_declared_scale_sizes_cover_the_four_specified_triples() -> None:
    assert [(s.lots, s.requests, s.entities) for s in SCALE_SIZES] == [
        (12, 40, 10),
        (30, 100, 20),
        (60, 200, 40),
        (120, 400, 60),
    ]
