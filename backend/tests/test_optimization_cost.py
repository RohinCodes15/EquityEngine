from optimization_helpers import lot, offer, pair, problem, request, verify_result

from app.optimization.engine import solve
from app.optimization.models import SolveConfig, Weights
from app.optimization.results import Result


def _stage(result: Result, name: str) -> str:
    return next(s.status for s in result.stages if s.name == name)


def test_unknown_cost_is_never_treated_as_zero() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1", cost=None)])

    result = solve(prob)

    verify_result(prob, result)
    assert result.costs is not None
    assert result.costs.units_with_unknown_cost == 6
    assert result.costs.cost_complete is False
    assert result.costs.total_cost_cents is None
    assert result.decisions[0].unit_cost_cents is None
    assert result.decisions[0].cost_cents is None
    assert _stage(result, "cost") == "SKIPPED"
    skipped = next(s for s in result.stages if s.name == "cost")
    assert skipped.skipped_reason is not None and "unknown" in skipped.skipped_reason
    assert any("unknown cost" in w for w in result.warnings)


def test_known_cost_equals_sum_of_decision_costs() -> None:
    prob = problem(
        [lot("L1", 4), lot("L2", 10)],
        [request("r1", "A", 9)],
        [pair("L1", "r1", cost=30), pair("L2", "r1", cost=70)],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert result.costs is not None
    assert result.costs.cost_stage_ran is True
    assert result.costs.known_cost_cents == sum(d.cost_cents or 0 for d in result.decisions)
    assert result.costs.known_cost_cents == 4 * 30 + 5 * 70
    assert result.costs.total_cost_cents == result.costs.known_cost_cents


def test_cheaper_offer_is_chosen_over_pricier_transfer_when_both_known() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r1", "A", 5)],
        [pair("L1", "r1", cost=50)],
        [offer("O1", 10, 20)],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert [(d.kind, d.quantity, d.cost_cents) for d in result.decisions] == [("purchase", 5, 100)]
    assert result.costs is not None and result.costs.known_cost_cents == 100


def test_cheaper_transfer_gets_a_cheaper_than_purchase_reason() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r1", "A", 5)],
        [pair("L1", "r1", cost=20)],
        [offer("O1", 10, 50)],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert [d.kind for d in result.decisions] == ["transfer"]
    assert any("cheaper than purchase" in r for r in result.decisions[0].reasons)


def test_no_cheaper_than_purchase_claim_when_a_side_is_unknown() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r1", "A", 5)],
        [pair("L1", "r1", cost=20)],
        [offer("O1", 10, None)],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert _stage(result, "cost") == "SKIPPED"  # an offer in play has an unknown price
    assert all("cheaper" not in r for d in result.decisions for r in d.reasons)


def test_weighted_mode_reports_term_breakdown_and_exchange_rate_warning() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r1", "A", 6)],
        [pair("L1", "r1", cost=3)],
    )
    weights = Weights(fulfillment=100, cost=1, fairness=2)

    result = solve(prob, SolveConfig(mode="weighted", weights=weights))

    verify_result(prob, result)
    assert result.weights == weights
    assert result.priority is None
    breakdown = result.objective_breakdown
    assert breakdown is not None
    assert breakdown.fulfillment_term == 0
    assert breakdown.cost_term == 18
    assert breakdown.fairness_term == 0
    assert breakdown.total == 18
    assert result.stages[0].name == "weighted" and result.stages[0].objective == 18
    assert any("exchange rate" in w for w in result.warnings)


def test_weighted_cost_term_is_omitted_with_warning_when_a_cost_is_unknown() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1")])

    result = solve(prob, SolveConfig(mode="weighted"))

    verify_result(prob, result)
    assert result.objective_breakdown is not None
    assert result.objective_breakdown.cost_term is None
    assert any("cost term omitted" in w for w in result.warnings)


def test_weighted_warns_when_cost_weight_can_outweigh_fulfillment() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1", cost=500)])

    result = solve(
        prob, SolveConfig(mode="weighted", weights=Weights(fulfillment=1, cost=1, fairness=0))
    )

    verify_result(prob, result)
    assert any(w.startswith("Cost dominates") for w in result.warnings)
    assert result.units_transferred == 0  # shipping costs more than the unmet unit is worth


def test_weighted_tiebreak_keeps_the_weighted_optimum() -> None:
    # Unit cost 1 with equal weights ties "ship" against "do not ship" in the weighted term.
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1", cost=1)])

    result = solve(
        prob, SolveConfig(mode="weighted", weights=Weights(fulfillment=1, cost=1, fairness=0))
    )

    verify_result(prob, result)
    breakdown = result.objective_breakdown
    assert breakdown is not None
    assert breakdown.total == result.stages[0].objective
