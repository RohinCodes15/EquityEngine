"""Exact expected allocations of the four baselines on tiny handmade problems."""

import pytest
from baseline_helpers import triples
from optimization_helpers import lot, offer, pair, problem, request

from app.optimization.baselines.algorithms import (
    cost_first,
    fcfs,
    highest_need_first,
    purchase_only,
    run_baseline,
)
from app.optimization.baselines.outcome import ALGORITHM_NAMES
from app.optimization.models import Problem

NO_COST_RANKING = (
    "cost ranking unavailable: all costs unknown, order is the fallback "
    "(tier, geography, request_id)"
)


def _contended_lot() -> Problem:
    """One lot of 10; B (6 units) arrives before A (8 units) in the problem's own order."""
    return problem(
        lots=[lot("L1", 10)],
        requests=[request("rB", "B", 6), request("rA", "A", 8)],
        pairs=[pair("L1", "rA"), pair("L1", "rB")],
    )


def test_fcfs_serves_requests_in_problem_order() -> None:
    outcome = fcfs(_contended_lot(), "current")

    assert outcome.status == "COMPLETED"
    assert triples(outcome) == [("L1", "rB", 6), ("L1", "rA", 4)]


def test_fcfs_honours_an_explicit_arrival_order() -> None:
    outcome = fcfs(_contended_lot(), "current", arrival_order=["rA", "rB"])

    assert triples(outcome) == [("L1", "rA", 8), ("L1", "rB", 2)]


def test_highest_need_first_differs_from_fcfs_on_the_same_input() -> None:
    outcome = highest_need_first(_contended_lot(), "current")

    assert triples(outcome) == [("L1", "rA", 8), ("L1", "rB", 2)]
    assert triples(outcome) != triples(fcfs(_contended_lot(), "current"))


def test_highest_need_first_breaks_equal_need_by_request_id() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r2", "B", 5), request("r1", "A", 5)],
        pairs=[pair("L1", "r1"), pair("L1", "r2")],
    )

    assert triples(highest_need_first(prob, "current")) == [("L1", "r1", 5)]


def test_fcfs_orders_lots_by_tier_then_geography_then_lot_id() -> None:
    prob = problem(
        lots=[lot("L1", 4), lot("L2", 4), lot("L3", 4), lot("L4", 4)],
        requests=[request("r", "A", 14)],
        pairs=[
            pair("L1", "r", tier="candidate_current", geo="same_state"),
            pair("L2", "r", tier="verified_current", geo="adjacent_state"),
            pair("L3", "r", tier="verified_current", geo="same_state"),
            pair("L4", "r", tier="verified_current", geo="same_state"),
        ],
    )

    assert triples(fcfs(prob, "current")) == [
        ("L3", "r", 4),
        ("L4", "r", 4),
        ("L2", "r", 4),
        ("L1", "r", 2),
    ]


def test_fcfs_takes_transfers_before_a_cheaper_purchase() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 8)],
        pairs=[pair("L1", "r", cost=500)],
        offers=[offer("O1", 100, 100)],
    )

    outcome = fcfs(prob, "current")

    assert triples(outcome) == [("L1", "r", 5), ("O1", "r", 3)]
    assert [d.kind for d in outcome.decisions] == ["transfer", "purchase"]


def test_fcfs_orders_offers_by_known_price_then_unknown_then_id() -> None:
    prob = problem(
        requests=[request("r", "A", 14)],
        offers=[offer("O1", 4, 50), offer("O2", 4, 40), offer("O3", 4, None), offer("O0", 4, 50)],
    )

    assert triples(fcfs(prob, "current")) == [
        ("O2", "r", 4),
        ("O0", "r", 4),
        ("O1", "r", 4),
        ("O3", "r", 2),
    ]


def test_cost_first_picks_the_cheaper_of_transfer_and_purchase() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 8)],
        pairs=[pair("L1", "r", cost=500)],
        offers=[offer("O1", 100, 100)],
    )

    outcome = cost_first(prob, "current")

    assert triples(outcome) == [("O1", "r", 8)]
    assert outcome.decisions[0].cost_cents == 800


def test_cost_first_uses_the_cheaper_transfer_when_it_is_cheaper() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 8)],
        pairs=[pair("L1", "r", cost=20)],
        offers=[offer("O1", 100, 100)],
    )

    assert triples(cost_first(prob, "current")) == [("L1", "r", 5), ("O1", "r", 3)]


def test_cost_first_ranks_unknown_cost_last() -> None:
    prob = problem(
        lots=[lot("L1", 10)],
        requests=[request("r", "A", 10)],
        pairs=[pair("L1", "r", cost=None)],
        offers=[offer("O1", 4, 1_000)],
    )

    outcome = cost_first(prob, "current")

    assert triples(outcome) == [("O1", "r", 4), ("L1", "r", 6)]
    assert NO_COST_RANKING not in outcome.warnings


def test_cost_first_breaks_cost_ties_by_tier_rank() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r1", "A", 5), request("r2", "B", 5)],
        pairs=[
            pair("L1", "r1", tier="candidate_current", cost=100),
            pair("L1", "r2", tier="verified_current", cost=100),
        ],
    )

    assert triples(cost_first(prob, "current")) == [("L1", "r2", 5)]


def test_cost_first_breaks_cost_ties_by_geography_then_request_then_source() -> None:
    geo = problem(
        lots=[lot("L1", 5)],
        requests=[request("r1", "A", 5), request("r2", "B", 5)],
        pairs=[
            pair("L1", "r1", geo="adjacent_state", cost=100),
            pair("L1", "r2", geo="same_state", cost=100),
        ],
    )
    by_request = problem(
        lots=[lot("L1", 5)],
        requests=[request("r2", "B", 5), request("r1", "A", 5)],
        pairs=[pair("L1", "r1", cost=100), pair("L1", "r2", cost=100)],
    )
    by_source = problem(
        lots=[lot("L2", 5), lot("L1", 5)],
        requests=[request("r", "A", 5)],
        pairs=[pair("L2", "r", cost=100), pair("L1", "r", cost=100)],
    )

    assert triples(cost_first(geo, "current")) == [("L1", "r2", 5)]
    assert triples(cost_first(by_request, "current")) == [("L1", "r1", 5)]
    assert triples(cost_first(by_source, "current")) == [("L1", "r", 5)]


def test_cost_first_ranks_a_transfer_before_an_equal_priced_offer() -> None:
    prob = problem(
        lots=[lot("L1", 3)],
        requests=[request("r", "A", 6)],
        pairs=[pair("L1", "r", cost=100)],
        offers=[offer("O1", 100, 100)],
    )

    assert triples(cost_first(prob, "current")) == [("L1", "r", 3), ("O1", "r", 3)]


def test_cost_first_warns_when_every_cost_is_unknown_and_uses_the_fallback_order() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r2", "B", 5), request("r1", "A", 5)],
        pairs=[pair("L1", "r1"), pair("L1", "r2")],
    )

    outcome = cost_first(prob, "current")

    assert NO_COST_RANKING in outcome.warnings
    assert triples(outcome) == [("L1", "r1", 5)]


def test_purchase_only_ignores_lots_and_reports_inventory_unused() -> None:
    prob = problem(
        lots=[lot("L1", 10), lot("L2", 4)],
        requests=[request("r", "A", 5)],
        pairs=[pair("L1", "r", cost=0), pair("L2", "r", cost=0)],
        offers=[offer("O1", 3, 50)],
    )

    outcome = purchase_only(prob, "current")

    assert triples(outcome) == [("O1", "r", 3)]
    assert all(d.kind == "purchase" for d in outcome.decisions)
    assert outcome.inventory_unused_units == 14


def test_purchase_only_follows_arrival_order_and_price_order() -> None:
    prob = problem(
        requests=[request("rB", "B", 4), request("rA", "A", 4)],
        offers=[offer("O1", 5, 50), offer("O2", 5, 40)],
    )

    assert triples(purchase_only(prob, "current")) == [
        ("O2", "rB", 4),
        ("O2", "rA", 1),
        ("O1", "rA", 3),
    ]
    assert triples(purchase_only(prob, "current", arrival_order=["rA", "rB"])) == [
        ("O2", "rA", 4),
        ("O2", "rB", 1),
        ("O1", "rB", 3),
    ]


def test_purchase_only_fulfils_nothing_without_offers() -> None:
    prob = problem(lots=[lot("L1", 216)], requests=[request("r", "A", 50)], pairs=[pair("L1", "r")])

    outcome = purchase_only(prob, "current")

    assert outcome.status == "COMPLETED"
    assert outcome.decisions == ()
    assert outcome.inventory_unused_units == 216


def test_offers_are_used_only_for_the_requests_device_type() -> None:
    prob = problem(
        requests=[request("r", "A", 5, "ap")],
        offers=[offer("Osw", 5, 10, "switch"), offer("Oap", 2, 90, "ap")],
    )

    assert triples(fcfs(prob, "current")) == [("Oap", "r", 2)]


def test_a_request_is_never_filled_beyond_its_demand() -> None:
    prob = problem(
        lots=[lot("L1", 50)],
        requests=[request("r", "A", 7)],
        pairs=[pair("L1", "r")],
        offers=[offer("O1", 50, 10)],
    )

    for name in ALGORITHM_NAMES:
        outcome = run_baseline(name, prob, "current", None)
        assert sum(d.quantity for d in outcome.decisions) <= 7


def test_scenario_filter_matches_the_engine() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 5)],
        pairs=[pair("L1", "r", tier="historical_replay")],
    )

    assert fcfs(prob, "current").decisions == ()
    assert triples(fcfs(prob, "historical_replay")) == [("L1", "r", 5)]


def test_arrival_order_must_name_known_distinct_requests_and_cover_all() -> None:
    prob = problem(requests=[request("r1", "A", 1), request("r2", "A", 1)])

    with pytest.raises(ValueError, match="unknown request"):
        fcfs(prob, "current", arrival_order=["r1", "r2", "ghost"])
    with pytest.raises(ValueError, match="duplicate"):
        fcfs(prob, "current", arrival_order=["r1", "r1", "r2"])
    with pytest.raises(ValueError, match="missing"):
        purchase_only(prob, "current", arrival_order=["r1"])


def test_zero_quantity_rows_are_dropped_like_the_engine_does() -> None:
    prob = problem(
        lots=[lot("L1", 5), lot("L0", 0)],
        requests=[request("r", "A", 5), request("r0", "A", 0)],
        pairs=[pair("L1", "r"), pair("L0", "r0")],
    )

    outcome = fcfs(prob, "current", arrival_order=["r0", "r"])

    assert triples(outcome) == [("L1", "r", 5)]
    assert any("quantity 0" in w for w in outcome.warnings)


def test_decisions_carry_tier_flags_and_a_reason() -> None:
    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r", "A", 5)],
        pairs=[pair("L1", "r", tier="verified_current", flags=("condition_unverified",))],
    )

    decision = fcfs(prob, "current").decisions[0]

    assert decision.kind == "transfer"
    assert decision.tier == "verified_current"
    assert decision.flags == ("condition_unverified",)
    assert decision.entity_id == "A" and decision.device_type == "ap"
    assert decision.reasons and decision.reasons[0].startswith("fcfs")


def test_run_baseline_rejects_unknown_names() -> None:
    with pytest.raises(ValueError, match="unknown baseline"):
        run_baseline("lottery", problem(), "current", None)
