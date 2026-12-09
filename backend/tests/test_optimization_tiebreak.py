from optimization_helpers import lot, pair, problem, request, verify_result

from app.optimization.engine import solve


def test_verified_pair_is_preferred_over_candidate_pair() -> None:
    prob = problem(
        [lot("L_cand", 10), lot("L_ver", 10)],
        [request("r1", "A", 5)],
        [
            pair("L_cand", "r1", tier="candidate_current"),
            pair("L_ver", "r1", tier="verified_current"),
        ],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert [(d.lot_id, d.tier) for d in result.decisions] == [("L_ver", "verified_current")]


def test_same_state_is_preferred_over_adjacent_state_at_equal_tier() -> None:
    prob = problem(
        [lot("L_adj", 10), lot("L_same", 10)],
        [request("r1", "A", 5)],
        [pair("L_adj", "r1", geo="adjacent_state"), pair("L_same", "r1", geo="same_state")],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert [d.lot_id for d in result.decisions] == ["L_same"]


def test_lexicographic_request_id_breaks_remaining_ties() -> None:
    prob = problem(
        [lot("L1", 5)],
        [request("r1", "A", 5), request("r2", "A", 5)],  # same fairness group
        [pair("L1", "r1"), pair("L1", "r2")],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert [(d.request_id, d.quantity) for d in result.decisions] == [("r1", 5)]


def test_tiebreak_never_ships_fewer_units_than_the_fulfillment_stage() -> None:
    prob = problem(
        [lot("L_cand", 3), lot("L_ver", 3)],
        [request("r1", "A", 6)],
        [
            pair("L_cand", "r1", tier="candidate_current"),
            pair("L_ver", "r1", tier="verified_current"),
        ],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert result.units_transferred == 6
    assert result.units_unmet == 0
