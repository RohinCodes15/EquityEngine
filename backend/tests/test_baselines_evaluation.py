"""The independent evaluator: rejects infeasible allocations, computes metrics correctly."""

from fractions import Fraction

import pytest
from baseline_helpers import SEEDS, scenario_for
from optimization_helpers import lot, offer, pair, problem, random_problem, request

from app.optimization.baselines.evaluation import Evaluation, evaluate, exact_json
from app.optimization.engine import solve
from app.optimization.models import Problem, SolveConfig
from app.optimization.prepare import prepare
from app.optimization.results import Decision


def transfer(
    lot_id: str, request_id: str, quantity: int, entity: str, cost: int | None = None
) -> Decision:
    return Decision(
        kind="transfer",
        lot_id=lot_id,
        request_id=request_id,
        entity_id=entity,
        device_type="ap",
        quantity=quantity,
        unit_cost_cents=cost,
        cost_cents=None if cost is None else cost * quantity,
        tier="candidate_current",
    )


def purchase(
    offer_id: str, request_id: str, quantity: int, entity: str, price: int | None = None
) -> Decision:
    return Decision(
        kind="purchase",
        offer_id=offer_id,
        request_id=request_id,
        entity_id=entity,
        device_type="ap",
        quantity=quantity,
        unit_cost_cents=price,
        cost_cents=None if price is None else price * quantity,
    )


def example() -> Problem:
    """A: 8 units, B: 4, C: 6 (C has no eligible lot and there are no offers: cap 0)."""
    return problem(
        lots=[lot("L1", 10)],
        requests=[request("rA", "A", 8), request("rB", "B", 4), request("rC", "C", 6)],
        pairs=[pair("L1", "rA", cost=100), pair("L1", "rB", cost=200)],
    )


def run(prob: Problem, decisions: list[Decision]) -> Evaluation:
    return evaluate(prepare(prob, "current"), decisions)


def test_feasible_allocation_has_no_violations() -> None:
    evaluation = run(
        example(), [transfer("L1", "rA", 5, "A", 100), transfer("L1", "rB", 4, "B", 200)]
    )

    assert evaluation.violations == ()
    assert evaluation.metrics is not None
    assert evaluation.budgets == "not_set"


def test_empty_allocation_is_feasible_with_zero_fulfilment() -> None:
    evaluation = run(example(), [])

    assert evaluation.violations == ()
    assert evaluation.metrics is not None
    assert evaluation.metrics.units_fulfilled == 0
    assert evaluation.metrics.inventory_unused_units == 10


def test_hand_calculated_metrics() -> None:
    evaluation = run(
        example(), [transfer("L1", "rA", 5, "A", 100), transfer("L1", "rB", 4, "B", 200)]
    )

    m = evaluation.metrics
    assert m is not None
    assert (m.units_fulfilled, m.total_demand_units, m.fulfillment_bps) == (9, 18, 5000)
    assert m.min_fairness_bps == 6250  # A: 5/8; B: 4/4; C unserviceable
    assert m.min_group_pct_of_demand == 0  # C is included here: 0 of 6
    assert m.min_group_bps_of_demand == 0
    assert m.jain_index == pytest.approx(169 / 178, abs=1e-6)
    assert m.jain_index == 0.949438
    assert m.groups_with_zero_fulfillment == 0
    assert (m.number_of_shipments, m.purchase_decisions) == (2, 0)
    assert (m.units_transferred, m.units_purchased) == (9, 0)
    assert m.transfer_cost_cents == 5 * 100 + 4 * 200
    assert m.transfer_cost_complete is True
    assert m.procurement_cost_cents == 0 and m.procurement_cost_complete is True
    assert m.units_with_unknown_cost == 0
    assert m.cost_per_fulfilled_unit_cents == Fraction(1300, 9)
    assert m.inventory_unused_units == 1


def test_zero_fulfilment_group_and_jain_one_half() -> None:
    evaluation = run(example(), [transfer("L1", "rA", 5, "A", 100)])

    m = evaluation.metrics
    assert m is not None
    assert m.min_fairness_bps == 0
    assert m.groups_with_zero_fulfillment == 1
    assert m.jain_index == 0.5  # ratios 5/8 and 0
    assert m.fulfillment_bps == 10000 * 5 // 18


def test_min_group_share_counts_every_group_not_only_serviceable() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("rA", "A", 4), request("rC", "C", 10, "switch")],
        pairs=[pair("L1", "rA", cost=1)],
    )

    m = run(prob, [transfer("L1", "rA", 4, "A", 1)]).metrics

    assert m is not None
    assert m.min_fairness_bps == 10000  # only A is serviceable
    assert m.min_group_pct_of_demand == 0  # the unserviceable switch group got 0 of 10


def test_min_group_share_is_an_exact_fraction_of_percent() -> None:
    prob = problem(lots=[lot("L1", 10)], requests=[request("rA", "A", 3)], pairs=[pair("L1", "rA")])

    m = run(prob, [transfer("L1", "rA", 1, "A")]).metrics

    assert m is not None
    assert m.min_group_pct_of_demand == Fraction(100, 3)
    assert exact_json(m.min_group_pct_of_demand) == "100/3"
    assert m.min_group_bps_of_demand == 3333


def test_unknown_costs_are_reported_not_zeroed() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("rA", "A", 8), request("rB", "B", 4)],
        pairs=[pair("L1", "rA", cost=100), pair("L1", "rB", cost=None)],
    )

    m = run(prob, [transfer("L1", "rA", 5, "A", 100), transfer("L1", "rB", 4, "B", None)]).metrics

    assert m is not None
    assert m.transfer_cost_cents == 500  # lower bound: known part only
    assert m.transfer_cost_complete is False
    assert m.units_with_unknown_cost == 4
    assert m.cost_per_fulfilled_unit_cents is None


def test_all_unknown_costs_report_none_for_that_kind() -> None:
    prob = problem(lots=[lot("L1", 10)], requests=[request("rA", "A", 8)], pairs=[pair("L1", "rA")])

    m = run(prob, [transfer("L1", "rA", 5, "A")]).metrics

    assert m is not None
    assert m.transfer_cost_cents is None
    assert m.transfer_cost_complete is False
    assert m.procurement_cost_cents == 0 and m.procurement_cost_complete is True
    assert m.units_with_unknown_cost == 5
    assert m.cost_per_fulfilled_unit_cents is None


def test_costs_split_between_transfers_and_purchases() -> None:
    prob = problem(
        lots=[lot("L1", 3)],
        requests=[request("rA", "A", 5)],
        pairs=[pair("L1", "rA", cost=10)],
        offers=[offer("O1", 5, 40)],
    )

    m = run(prob, [transfer("L1", "rA", 3, "A", 10), purchase("O1", "rA", 2, "A", 40)]).metrics

    assert m is not None
    assert (m.transfer_cost_cents, m.procurement_cost_cents) == (30, 80)
    assert m.cost_per_fulfilled_unit_cents == Fraction(110, 5)
    assert (m.number_of_shipments, m.purchase_decisions) == (1, 1)


def test_jain_index_is_none_when_nothing_is_fulfilled_or_no_group_is_serviceable() -> None:
    nothing = run(example(), []).metrics
    unserviceable = run(problem(requests=[request("rA", "A", 5)]), []).metrics

    assert nothing is not None and nothing.jain_index is None
    assert unserviceable is not None
    assert unserviceable.jain_index is None
    assert unserviceable.min_fairness_bps is None


def test_over_shipping_a_lot_is_a_violation() -> None:
    prob = problem(
        lots=[lot("L1", 10)], requests=[request("rA", "A", 12)], pairs=[pair("L1", "rA")]
    )

    evaluation = run(prob, [transfer("L1", "rA", 11, "A")])

    assert any("lot L1" in v and "exceeds quantity" in v for v in evaluation.violations)
    assert evaluation.metrics is None


def test_over_filling_a_request_is_a_violation() -> None:
    prob = problem(lots=[lot("L1", 10)], requests=[request("rA", "A", 8)], pairs=[pair("L1", "rA")])

    evaluation = run(prob, [transfer("L1", "rA", 9, "A")])

    assert any("request rA" in v and "exceeds demand" in v for v in evaluation.violations)


def test_over_buying_an_offer_is_a_violation() -> None:
    prob = problem(requests=[request("rA", "A", 20)], offers=[offer("O1", 5, 10)])

    evaluation = run(prob, [purchase("O1", "rA", 6, "A", 10)])

    assert any("offer O1" in v and "exceeds capacity" in v for v in evaluation.violations)


def test_ineligible_or_unknown_transfer_pair_is_a_violation() -> None:
    evaluation = run(example(), [transfer("L1", "rC", 1, "C")])
    ghost = run(example(), [transfer("L9", "rA", 1, "A")])

    assert any("not an eligible pair" in v for v in evaluation.violations)
    assert any("not an eligible pair" in v for v in ghost.violations)


def test_unknown_request_or_offer_is_a_violation() -> None:
    prob = problem(requests=[request("rA", "A", 5)], offers=[offer("O1", 5, 10)])

    assert any(
        "unknown request" in v for v in run(prob, [purchase("O1", "zz", 1, "A", 10)]).violations
    )
    assert any(
        "unknown offer" in v for v in run(prob, [purchase("O9", "rA", 1, "A", 10)]).violations
    )


def test_duplicate_decision_is_a_violation() -> None:
    prob = problem(lots=[lot("L1", 10)], requests=[request("rA", "A", 8)], pairs=[pair("L1", "rA")])

    evaluation = run(prob, [transfer("L1", "rA", 2, "A"), transfer("L1", "rA", 3, "A")])

    assert any("duplicate" in v for v in evaluation.violations)


@pytest.mark.parametrize("quantity", [0, -3])
def test_zero_or_negative_quantity_is_a_violation(quantity: int) -> None:
    prob = problem(lots=[lot("L1", 10)], requests=[request("rA", "A", 8)], pairs=[pair("L1", "rA")])

    evaluation = run(prob, [transfer("L1", "rA", quantity, "A")])

    assert any("non-positive quantity" in v for v in evaluation.violations)


def test_device_type_mismatch_is_a_violation() -> None:
    prob = problem(lots=[lot("L1", 10)], requests=[request("rA", "A", 8)], pairs=[pair("L1", "rA")])
    wrong = transfer("L1", "rA", 2, "A").model_copy(update={"device_type": "switch"})
    offer_mismatch = problem(
        requests=[request("rA", "A", 5, "ap")], offers=[offer("O1", 5, 10, "switch")]
    )

    assert any("device type" in v for v in run(prob, [wrong]).violations)
    assert any(
        "device type" in v
        for v in run(offer_mismatch, [purchase("O1", "rA", 1, "A", 10)]).violations
    )


def test_global_budget_exceeded_is_a_violation() -> None:
    prob = problem(
        requests=[request("rA", "A", 20)], offers=[offer("O1", 20, 100)], global_budget=500
    )

    over = run(prob, [purchase("O1", "rA", 6, "A", 100)])
    exact = run(prob, [purchase("O1", "rA", 5, "A", 100)])

    assert any("global budget" in v and "600" in v for v in over.violations)
    assert exact.violations == () and exact.budgets == "checked"


def test_entity_budget_exceeded_is_a_violation() -> None:
    prob = problem(
        requests=[request("rA", "A", 20), request("rB", "B", 20)],
        offers=[offer("O1", 40, 100)],
        entity_budgets={"A": 300},
    )

    evaluation = run(prob, [purchase("O1", "rA", 4, "A", 100), purchase("O1", "rB", 9, "B", 100)])

    assert any("entity budget A" in v for v in evaluation.violations)
    assert not any("entity budget B" in v for v in evaluation.violations)


def test_budget_is_not_evaluable_when_a_cost_in_play_is_unknown() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("rA", "A", 5)],
        pairs=[pair("L1", "rA", cost=None)],
        offers=[offer("O1", 5, 10)],
        global_budget=1,
    )

    evaluation = run(prob, [purchase("O1", "rA", 5, "A", 10)])

    assert evaluation.budgets == "not_evaluable"
    assert evaluation.violations == ()


def test_decision_costs_are_taken_from_the_source_not_from_the_decision() -> None:
    prob = problem(
        lots=[lot("L1", 10)], requests=[request("rA", "A", 8)], pairs=[pair("L1", "rA", cost=100)]
    )

    lying = transfer("L1", "rA", 2, "A", cost=1)
    evaluation = run(prob, [lying])

    assert any("unit cost" in v for v in evaluation.violations)


def test_decision_entity_and_tier_must_match_the_source() -> None:
    prob = problem(lots=[lot("L1", 10)], requests=[request("rA", "A", 8)], pairs=[pair("L1", "rA")])
    wrong_entity = transfer("L1", "rA", 2, "Z")
    wrong_tier = transfer("L1", "rA", 2, "A").model_copy(update={"tier": "verified_current"})

    assert any("entity" in v for v in run(prob, [wrong_entity]).violations)
    assert any("tier" in v for v in run(prob, [wrong_tier]).violations)


def test_ineligible_tier_for_the_scenario_is_not_an_eligible_pair() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("rA", "A", 8)],
        pairs=[pair("L1", "rA", tier="historical_replay")],
    )

    evaluation = run(prob, [transfer("L1", "rA", 2, "A")])

    assert any("not an eligible pair" in v for v in evaluation.violations)


def test_exact_json_renders_integers_fractions_and_none() -> None:
    assert exact_json(Fraction(6, 3)) == 2
    assert exact_json(Fraction(7, 2)) == "7/2"
    assert exact_json(5) == 5
    assert exact_json(None) is None


@pytest.mark.parametrize("seed", SEEDS)
def test_engine_decisions_score_with_zero_violations(seed: int) -> None:
    prob = random_problem(seed)
    scenario = scenario_for(seed)
    config = SolveConfig(scenario=scenario, mode="staged")

    result = solve(prob, config)

    evaluation = evaluate(prepare(prob, scenario), result.decisions)
    assert evaluation.violations == ()
    if result.status in ("OPTIMAL", "FEASIBLE"):
        m = evaluation.metrics
        assert m is not None
        assert m.units_fulfilled == result.total_demand_units - result.units_unmet
        assert m.min_fairness_bps == result.min_fairness_bps
        assert m.units_transferred == result.units_transferred
        assert m.units_purchased == result.units_purchased
