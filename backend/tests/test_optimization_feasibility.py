from optimization_helpers import (
    lot,
    offer,
    pair,
    problem,
    request,
    two_entity_one_lot,
    verify_result,
)

from app.optimization.engine import solve
from app.optimization.models import SolveConfig
from app.optimization.results import Result


def _unmet_causes(result: Result) -> dict[str, str]:
    return {u.request_id: u.cause for u in result.unmet}


def test_single_lot_fills_request_and_reports_remaining() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1")])

    result = solve(prob)

    verify_result(prob, result)
    assert result.status == "OPTIMAL"
    assert [(d.kind, d.lot_id, d.quantity) for d in result.decisions] == [("transfer", "L1", 6)]
    assert (result.lots[0].shipped, result.lots[0].remaining) == (6, 4)
    assert result.unmet == ()


def test_scarce_lot_leaves_unmet_demand_with_supply_exhausted() -> None:
    prob = problem(
        [lot("L1", 5)],
        [request("r1", "A", 4), request("r2", "B", 4)],
        [pair("L1", "r1"), pair("L1", "r2")],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert result.units_transferred == 5
    assert result.units_unmet == 3
    assert set(_unmet_causes(result).values()) == {"supply_exhausted"}


def test_purchase_from_offer_respects_capacity_and_costs_known() -> None:
    prob = problem(
        requests=[request("r1", "A", 5)],
        offers=[offer("O1", 3, 100)],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert [(d.kind, d.offer_id, d.quantity, d.cost_cents) for d in result.decisions] == [
        ("purchase", "O1", 3, 300)
    ]
    assert (result.offers[0].purchased, result.offers[0].remaining) == (3, 0)
    assert result.costs is not None and result.costs.total_cost_cents == 300
    assert _unmet_causes(result) == {"r1": "supply_exhausted"}


def test_offer_only_serves_requests_of_its_own_device_type() -> None:
    prob = problem(
        requests=[request("r1", "A", 5, "switch")],
        offers=[offer("O1", 50, 100, "ap")],
    )

    result = solve(prob)

    assert result.decisions == ()
    assert _unmet_causes(result) == {"r1": "no_eligible_option"}


def test_global_budget_limits_spend_and_marks_budget_at_limit() -> None:
    prob = problem(
        [lot("L1", 100)], [request("r1", "A", 10)], [pair("L1", "r1", cost=100)], global_budget=250
    )

    result = solve(prob)

    verify_result(prob, result)
    assert result.units_transferred == 2
    assert result.costs is not None and result.costs.known_cost_cents == 200
    assert _unmet_causes(result) == {"r1": "budget_at_limit"}
    assert any(z.family == "global_budget" for z in result.zero_slack_constraints) is False


def test_zero_global_budget_with_only_paid_options_leaves_everything_unmet() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r1", "A", 4)],
        [pair("L1", "r1", cost=50)],
        [offer("O1", 10, 80)],
        global_budget=0,
    )

    result = solve(prob)

    verify_result(prob, result)
    assert result.decisions == ()
    assert _unmet_causes(result) == {"r1": "budget_at_limit"}
    assert any(z.name == "global_budget" for z in result.zero_slack_constraints)


def test_entity_budget_binds_only_that_entity() -> None:
    prob = problem(
        [lot("L1", 100)],
        [request("r_a", "A", 20), request("r_b", "B", 20)],
        [pair("L1", "r_a", cost=10), pair("L1", "r_b", cost=10)],
        entity_budgets={"A": 50},
    )

    result = solve(prob)

    verify_result(prob, result)
    received = {d.entity_id: d.quantity for d in result.decisions}
    assert received == {"A": 5, "B": 20}
    assert _unmet_causes(result) == {"r_a": "budget_at_limit"}
    names = {z.name for z in result.zero_slack_constraints if z.family == "entity_budget"}
    assert names == {"entity_budget:A"}


def test_budget_with_unknown_costs_is_not_evaluable_and_lists_offenders() -> None:
    prob = problem(
        [lot("L1", 10), lot("L2", 5)],
        [request("r1", "A", 5)],
        [pair("L1", "r1", cost=None), pair("L2", "r1", cost=20)],
        [offer("O1", 5, None)],
        global_budget=1_000,
    )

    result = solve(prob)

    assert result.status == "BUDGET_NOT_EVALUABLE"
    assert result.decisions == ()
    assert result.budget_check is not None
    assert result.budget_check.offending_lots == ("L1",)
    assert result.budget_check.offending_offers == ("O1",)
    assert result.budget_check.budgets_set == ("global_budget",)


def test_entity_budget_with_unknown_costs_is_not_evaluable() -> None:
    prob = problem(
        [lot("L1", 10)], [request("r1", "A", 5)], [pair("L1", "r1")], entity_budgets={"A": 10}
    )

    result = solve(prob)

    assert result.status == "BUDGET_NOT_EVALUABLE"
    assert result.budget_check is not None
    assert result.budget_check.budgets_set == ("entity_budget:A",)


def test_unknown_cost_offer_of_unrequested_type_does_not_block_budget() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r1", "A", 5)],
        [pair("L1", "r1", cost=10)],
        [offer("O1", 5, None, "switch")],
        global_budget=1_000,
    )

    result = solve(prob)

    verify_result(prob, result)
    assert result.status == "OPTIMAL"


def test_no_pairs_and_no_offers_leaves_all_demand_unmet_without_eligible_option() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 5), request("r2", "B", 3)])

    result = solve(prob)

    verify_result(prob, result)
    assert result.decisions == ()
    assert _unmet_causes(result) == {"r1": "no_eligible_option", "r2": "no_eligible_option"}
    assert result.min_fairness_bps is None
    assert len(result.unserviceable_groups) == 2
    assert next(s for s in result.stages if s.name == "fairness").status == "SKIPPED"


def test_floor_above_achievable_minimum_is_infeasible_and_names_the_floor() -> None:
    prob = two_entity_one_lot()

    result = solve(prob, SolveConfig(floor_bps=6_000))

    assert result.status == "INFEASIBLE"
    assert result.decisions == ()
    assert result.infeasibility_core is not None
    assert result.infeasibility_core.constraints == ("fairness_floor",)
    assert result.infeasibility_core.families == ("fairness_floor",)


def test_floor_equal_to_achievable_minimum_is_met() -> None:
    prob = two_entity_one_lot()

    result = solve(prob, SolveConfig(floor_bps=5_000))

    verify_result(prob, result)
    assert result.status == "OPTIMAL"
    assert result.min_fairness_bps is not None and result.min_fairness_bps >= 5_000
    assert any(z.name == "fairness_floor" for z in result.zero_slack_constraints)


def test_floor_and_zero_budget_together_name_both_causes() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r_a", "A", 10), request("r_b", "B", 10)],
        [pair("L1", "r_a", cost=100), pair("L1", "r_b", cost=100)],
        global_budget=0,
    )

    result = solve(prob, SolveConfig(floor_bps=5_000))

    assert result.status == "INFEASIBLE"
    assert result.infeasibility_core is not None
    assert set(result.infeasibility_core.constraints) == {"fairness_floor", "global_budget"}


def test_staged_stage_order_follows_default_priority() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1", cost=5)])

    result = solve(prob)

    assert [s.name for s in result.stages] == [
        "fulfillment",
        "cost",
        "fairness",
        "tiebreak_tier",
        "tiebreak_geography",
        "tiebreak_request_id",
    ]
    assert {s.status for s in result.stages} == {"OPTIMAL"}
    assert result.priority == ("fulfillment", "cost", "fairness")


def test_priority_can_put_fulfillment_first() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1", cost=5)])

    result = solve(prob, SolveConfig(priority=("fulfillment", "cost", "fairness")))

    verify_result(prob, result)
    assert [s.name for s in result.stages[:3]] == ["fulfillment", "cost", "fairness"]
    assert result.priority == ("fulfillment", "cost", "fairness")
