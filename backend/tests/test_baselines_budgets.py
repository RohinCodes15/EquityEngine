"""Budget handling of the four baselines: whole-cent cuts, free options, not-evaluable rule."""

import pytest
from baseline_helpers import triples
from optimization_helpers import lot, offer, pair, problem, request

from app.optimization.baselines.algorithms import cost_first, fcfs, run_baseline
from app.optimization.baselines.outcome import ALGORITHM_NAMES


def test_global_budget_cuts_a_purchase_to_whole_units() -> None:
    prob = problem(
        requests=[request("r", "A", 10)], offers=[offer("O1", 10, 100)], global_budget=250
    )

    outcome = fcfs(prob, "current")

    assert triples(outcome) == [("O1", "r", 2)]
    assert outcome.decisions[0].cost_cents == 200


def test_entity_budget_cuts_only_that_entity() -> None:
    prob = problem(
        requests=[request("r1", "A", 4), request("r2", "B", 4)],
        offers=[offer("O1", 20, 100)],
        entity_budgets={"A": 150},
    )

    assert triples(fcfs(prob, "current")) == [("O1", "r1", 1), ("O1", "r2", 4)]


def test_both_global_and_entity_budgets_bind_at_the_tighter_one() -> None:
    prob = problem(
        requests=[request("r1", "A", 5), request("r2", "B", 5)],
        offers=[offer("O1", 20, 100)],
        global_budget=700,
        entity_budgets={"A": 300},
    )

    assert triples(fcfs(prob, "current")) == [("O1", "r1", 3), ("O1", "r2", 4)]


def test_a_free_option_is_not_limited_by_a_zero_budget() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 5)],
        pairs=[pair("L1", "r", cost=0)],
        offers=[offer("O1", 5, 10)],
        global_budget=0,
    )

    for name in ("fcfs", "cost_first", "highest_need_first"):
        outcome = run_baseline(name, prob, "current", None)
        assert triples(outcome) == [("L1", "r", 5)]
        assert outcome.decisions[0].cost_cents == 0


def test_cost_first_spends_the_budget_on_the_cheapest_option_first() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("r", "A", 10)],
        pairs=[pair("L1", "r", cost=300)],
        offers=[offer("O1", 10, 100)],
        global_budget=700,
    )

    outcome = cost_first(prob, "current")

    assert triples(outcome) == [("O1", "r", 7)]


@pytest.mark.parametrize("name", ALGORITHM_NAMES)
def test_budget_with_an_unknown_cost_in_play_is_not_evaluable(name: str) -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 5)],
        pairs=[pair("L1", "r", cost=None)],
        offers=[offer("O1", 5, 10)],
        global_budget=1_000,
    )

    outcome = run_baseline(name, prob, "current", None)

    assert outcome.status == "BUDGET_NOT_EVALUABLE"
    assert outcome.decisions == ()
    assert any("not evaluable" in w for w in outcome.warnings)


def test_unknown_costs_without_any_budget_are_allowed() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 5)],
        pairs=[pair("L1", "r", cost=None)],
        offers=[offer("O1", 5, None)],
    )

    outcome = fcfs(prob, "current")

    assert triples(outcome) == [("L1", "r", 5)]
    assert outcome.decisions[0].unit_cost_cents is None
    assert outcome.decisions[0].cost_cents is None
