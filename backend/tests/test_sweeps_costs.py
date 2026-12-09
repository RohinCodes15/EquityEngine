"""Savings and total-cost definitions on hand-calculated examples (synthetic fixtures only)."""

from optimization_helpers import lot, offer, pair, problem, request

from app.optimization.baselines.evaluation import evaluate
from app.optimization.models import Problem
from app.optimization.prepare import prepare
from app.optimization.results import Decision
from app.optimization.sweeps.costs import cost_block


def transfer(lot_id: str, request_id: str, entity: str, qty: int, unit: int | None) -> Decision:
    return Decision(
        kind="transfer",
        lot_id=lot_id,
        request_id=request_id,
        entity_id=entity,
        device_type="ap",
        quantity=qty,
        unit_cost_cents=unit,
        cost_cents=None if unit is None else unit * qty,
        tier="candidate_current",
    )


def purchase(offer_id: str, request_id: str, entity: str, qty: int, unit: int | None) -> Decision:
    return Decision(
        kind="purchase",
        offer_id=offer_id,
        request_id=request_id,
        entity_id=entity,
        device_type="ap",
        quantity=qty,
        unit_cost_cents=unit,
        cost_cents=None if unit is None else unit * qty,
    )


def known_problem() -> Problem:
    return problem(
        lots=[lot("L1", 10)],
        requests=[request("r1", "A", 10), request("r2", "B", 10)],
        pairs=[pair("L1", "r1", cost=100), pair("L1", "r2", cost=100)],
        offers=[offer("O1", 50, 300), offer("O2", 50, 250)],
    )


def block_for(prob: Problem, decisions: list[Decision]):  # type: ignore[no-untyped-def]
    prep = prepare(prob, "current")
    evaluation = evaluate(prep, decisions)
    assert evaluation.violations == ()
    assert evaluation.metrics is not None
    return cost_block(prep, decisions, evaluation.metrics)


def test_total_cost_is_transfer_plus_procurement() -> None:
    decisions = [
        transfer("L1", "r1", "A", 6, 100),  # 600
        purchase("O2", "r2", "B", 4, 250),  # 1000
    ]

    block = block_for(known_problem(), decisions)

    assert block.total_cost_cents == 1_600


def test_savings_values_fulfilled_units_at_the_cheapest_offer_price() -> None:
    # 10 units fulfilled; cheapest offer price is 250 -> all-purchase value 2500.
    decisions = [transfer("L1", "r1", "A", 6, 100), purchase("O2", "r2", "B", 4, 250)]

    block = block_for(known_problem(), decisions)

    assert block.all_purchase_value_cents == 2_500
    assert block.savings_vs_all_purchase_cents == 2_500 - 1_600


def test_savings_can_be_negative_when_transfers_cost_more_than_buying() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("r1", "A", 10)],
        pairs=[pair("L1", "r1", cost=1_000)],
        offers=[offer("O1", 50, 200)],
    )

    block = block_for(prob, [transfer("L1", "r1", "A", 10, 1_000)])

    assert block.total_cost_cents == 10_000
    assert block.savings_vs_all_purchase_cents == 2_000 - 10_000


def test_no_decisions_cost_zero_and_savings_zero() -> None:
    block = block_for(known_problem(), [])

    assert block.total_cost_cents == 0
    assert block.savings_vs_all_purchase_cents == 0


def test_unknown_decision_cost_gives_none_never_zero() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("r1", "A", 10)],
        pairs=[pair("L1", "r1", cost=None)],
        offers=[offer("O1", 50, 200)],
    )

    block = block_for(prob, [transfer("L1", "r1", "A", 10, None)])

    assert block.total_cost_cents is None
    assert block.savings_vs_all_purchase_cents is None
    assert block.total_cost_reason is not None and "unknown" in block.total_cost_reason
    assert block.savings_reason is not None


def test_no_offer_to_value_units_gives_none_savings_but_known_total_cost() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("r1", "A", 10)],
        pairs=[pair("L1", "r1", cost=100)],
    )

    block = block_for(prob, [transfer("L1", "r1", "A", 10, 100)])

    assert block.total_cost_cents == 1_000
    assert block.savings_vs_all_purchase_cents is None
    assert block.savings_reason is not None and "offer" in block.savings_reason


def test_offers_with_unknown_price_cannot_value_units() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("r1", "A", 10)],
        pairs=[pair("L1", "r1", cost=100)],
        offers=[offer("O1", 50, None)],
    )

    block = block_for(prob, [transfer("L1", "r1", "A", 10, 100)])

    assert block.savings_vs_all_purchase_cents is None


def test_valuation_uses_the_device_type_of_each_request() -> None:
    prob = problem(
        lots=[lot("L1", 10, "ap"), lot("L2", 10, "switch")],
        requests=[request("r1", "A", 10, "ap"), request("r2", "B", 10, "switch")],
        pairs=[pair("L1", "r1", cost=10), pair("L2", "r2", cost=10)],
        offers=[offer("O1", 50, 100, "ap"), offer("O2", 50, 400, "switch")],
    )
    switch = transfer("L2", "r2", "B", 10, 10).model_copy(update={"device_type": "switch"})

    block = block_for(prob, [transfer("L1", "r1", "A", 10, 10), switch])

    assert block.all_purchase_value_cents == 10 * 100 + 10 * 400
    assert block.total_cost_cents == 200
