from optimization_helpers import lot, pair, problem, request, two_entity_one_lot, verify_result

from app.optimization.engine import solve
from app.optimization.models import SolveConfig, Weights
from app.optimization.results import GroupFairness, Result


def _by_entity(result: Result) -> dict[tuple[str, str], GroupFairness]:
    return {(g.entity_id, g.device_type): g for g in result.groups}


def test_staged_fairness_first_splits_one_lot_evenly() -> None:
    prob = two_entity_one_lot(lot_qty=10, each=10)

    result = solve(prob, SolveConfig(preset="fairness_first"))

    verify_result(prob, result)
    received = {d.entity_id: d.quantity for d in result.decisions}
    assert received == {"A": 5, "B": 5}
    assert result.min_fairness_bps == 5_000
    assert result.stages[0].name == "fairness" and result.stages[0].objective == 5_000


def test_weighted_with_zero_fairness_weight_can_give_a_worse_minimum() -> None:
    prob = two_entity_one_lot(lot_qty=10, each=10)

    staged = solve(prob)
    weighted = solve(
        prob, SolveConfig(mode="weighted", weights=Weights(fulfillment=1, cost=1, fairness=0))
    )

    verify_result(prob, weighted)
    assert staged.min_fairness_bps == 5_000
    assert weighted.min_fairness_bps == 0
    assert weighted.units_transferred == 10  # still ships everything, just unevenly


def test_weighted_with_fairness_weight_recovers_the_even_split() -> None:
    prob = two_entity_one_lot(lot_qty=10, each=10)

    result = solve(
        prob, SolveConfig(mode="weighted", weights=Weights(fulfillment=1, cost=1, fairness=5))
    )

    assert result.min_fairness_bps == 5_000


def test_maximin_ignores_structurally_unserviceable_groups() -> None:
    prob = problem(
        [lot("L1", 10)],
        [
            request("r_a", "A", 10),
            request("r_b", "B", 10),
            request("r_c", "C", 7, "switch"),  # no switch lot, no offer, no pair
        ],
        [pair("L1", "r_a"), pair("L1", "r_b")],
    )

    result = solve(prob)

    verify_result(prob, result)
    assert result.min_fairness_bps == 5_000
    assert [(g.entity_id, g.device_type) for g in result.unserviceable_groups] == [("C", "switch")]
    unserviceable = _by_entity(result)[("C", "switch")]
    assert not unserviceable.serviceable
    assert unserviceable.pct_of_cap is None and unserviceable.fairness_bps is None
    assert unserviceable.pct_of_demand == 0.0
    assert result.bottleneck_group is not None and result.bottleneck_group.entity_id in {"A", "B"}


def test_fairness_groups_never_mix_device_types() -> None:
    prob = problem(
        [lot("L_ap", 10, "ap"), lot("L_sw", 2, "switch")],
        [request("r_ap", "A", 10, "ap"), request("r_sw", "A", 10, "switch")],
        [pair("L_ap", "r_ap"), pair("L_sw", "r_sw")],
    )

    result = solve(prob)

    verify_result(prob, result)
    groups = _by_entity(result)
    assert set(groups) == {("A", "ap"), ("A", "switch")}
    assert groups[("A", "ap")].cap_units == 10
    assert groups[("A", "switch")].cap_units == 2  # measured against what the group could get
    assert groups[("A", "switch")].fairness_bps == 10_000
    assert groups[("A", "switch")].pct_of_demand == 20.0
    assert groups[("A", "switch")].pct_of_cap == 100.0


def test_cap_counts_a_shared_lot_once_per_group() -> None:
    prob = problem(
        [lot("L1", 6)],
        [request("r1", "A", 4), request("r2", "A", 4)],
        [pair("L1", "r1"), pair("L1", "r2")],
    )

    result = solve(prob)

    assert _by_entity(result)[("A", "ap")].cap_units == 6  # min(demand 8, lot 6), not 12


def test_bottleneck_group_is_the_lowest_share_of_cap() -> None:
    prob = problem(
        [lot("L1", 10)],
        [request("r_a", "A", 10), request("r_b", "B", 3)],
        [pair("L1", "r_a"), pair("L1", "r_b")],
    )

    result = solve(prob)

    verify_result(prob, result)
    # caps are 10 and 3; the whole-unit maximin gives B 3 of 3 (100%) and A 7 of 10 (70%)
    assert result.min_fairness_bps == 7_000
    bottleneck = [g for g in result.groups if g.is_bottleneck]
    assert len(bottleneck) == 1
    assert result.bottleneck_group is not None
    assert result.bottleneck_group.entity_id == bottleneck[0].entity_id
    assert bottleneck[0].fairness_bps == result.min_fairness_bps


def test_fairness_decisions_carry_a_reason_when_fairness_stage_ran() -> None:
    result = solve(two_entity_one_lot())

    assert all(
        any(r.startswith("fairness stage allocated") for r in d.reasons) for d in result.decisions
    )
    assert all(
        any("fills" in r and "% of request" in r for r in d.reasons) for d in result.decisions
    )


def test_rounding_and_scarcity_warning_is_emitted_for_competing_groups() -> None:
    result = solve(two_entity_one_lot())

    assert any("whole-unit" in w for w in result.warnings)
