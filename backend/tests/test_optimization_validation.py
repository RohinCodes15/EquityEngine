import pytest
from optimization_helpers import lot, offer, pair, problem, request
from pydantic import ValidationError

from app.optimization.engine import ModelInvalidError, raise_if_model_invalid, solve
from app.optimization.model_builder import ModelTooLargeError
from app.optimization.models import (
    DemandRequest,
    EligiblePair,
    SolveConfig,
    SupplierOffer,
    SupplyLot,
    Weights,
)


def test_negative_quantity_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SupplyLot(lot_id="L", device_type="ap", quantity=-1)
    with pytest.raises(ValidationError):
        DemandRequest(request_id="r", entity_id="E", device_type="ap", quantity=-5)


def test_quantity_above_limit_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SupplyLot(lot_id="L", device_type="ap", quantity=1_000_001)


def test_unit_cost_outside_range_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SupplierOffer(offer_id="O", device_type="ap", capacity=1, unit_price_cents=-1)
    with pytest.raises(ValidationError):
        EligiblePair(
            lot_id="L", request_id="r", tier="candidate_current", unit_cost_cents=100_000_001
        )


def test_unit_cost_none_is_kept_as_unknown() -> None:
    assert pair("L", "r").unit_cost_cents is None
    assert offer("O", 1, None).unit_price_cents is None


def test_duplicate_lot_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate lot_id"):
        problem(lots=[lot("L", 1), lot("L", 2)])


def test_duplicate_request_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate request_id"):
        problem(requests=[request("r", "A", 1), request("r", "B", 2)])


def test_duplicate_offer_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate offer_id"):
        problem(offers=[offer("O", 1, 5), offer("O", 2, 6)])


def test_duplicate_pairs_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate pair"):
        problem(
            lots=[lot("L", 1)],
            requests=[request("r", "A", 1)],
            pairs=[pair("L", "r"), pair("L", "r", tier="verified_current")],
        )


def test_dangling_pair_lot_is_rejected() -> None:
    with pytest.raises(ValidationError, match="unknown lot_id"):
        problem(requests=[request("r", "A", 1)], pairs=[pair("missing", "r")])


def test_dangling_pair_request_is_rejected() -> None:
    with pytest.raises(ValidationError, match="unknown request_id"):
        problem(lots=[lot("L", 1)], pairs=[pair("L", "missing")])


def test_pair_with_mismatched_device_types_is_rejected() -> None:
    with pytest.raises(ValidationError, match="different device types"):
        problem(
            lots=[lot("L", 1, "ap")],
            requests=[request("r", "A", 1, "switch")],
            pairs=[pair("L", "r")],
        )


def test_entity_budget_for_unknown_entity_is_rejected() -> None:
    with pytest.raises(ValidationError, match="unknown entity_id"):
        problem(requests=[request("r", "A", 1)], entity_budgets={"Z": 5})


def test_all_zero_weights_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Weights(fulfillment=0, cost=0, fairness=0)


def test_negative_weight_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Weights(fulfillment=-1)


def test_priority_must_be_a_permutation() -> None:
    with pytest.raises(ValidationError, match="permutation"):
        SolveConfig(priority=("fairness", "fairness", "cost"))


def test_floor_outside_basis_points_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SolveConfig(floor_bps=10_001)


def test_zero_quantity_rows_are_filtered_with_a_warning() -> None:
    prob = problem(
        lots=[lot("L0", 0), lot("L1", 4)],
        requests=[request("r0", "A", 0), request("r1", "A", 3)],
        pairs=[pair("L0", "r1"), pair("L1", "r0"), pair("L1", "r1")],
    )

    result = solve(prob)

    assert [d.lot_id for d in result.decisions] == ["L1"]
    assert [row.lot_id for row in result.lots] == ["L1"]
    assert any("1 lot(s) with quantity 0" in w for w in result.warnings)
    assert any("1 request(s) with quantity 0" in w for w in result.warnings)


def test_model_invalid_maps_to_a_clear_error() -> None:
    with pytest.raises(ModelInvalidError, match="CP-SAT rejected the model: bad domain"):
        raise_if_model_invalid("MODEL_INVALID", "bad domain")
    raise_if_model_invalid("OPTIMAL", "")


def test_weighted_objective_that_could_overflow_is_rejected_explicitly() -> None:
    prob = problem(
        [lot("L1", 1_000_000)],
        [request("r1", "A", 1_000_000)],
        [pair("L1", "r1", cost=100_000_000)],
    )
    config = SolveConfig(
        mode="weighted", weights=Weights(fulfillment=1, cost=1_000_000, fairness=1)
    )

    with pytest.raises(ModelTooLargeError, match="safe CP-SAT integer range"):
        solve(prob, config)


def test_extreme_but_in_range_costs_solve_without_overflow() -> None:
    prob = problem(
        [lot("L1", 1_000_000)],
        [request("r1", "A", 1_000_000)],
        [pair("L1", "r1", cost=100_000_000)],
    )

    result = solve(prob)

    assert result.status == "OPTIMAL"
    assert result.costs is not None
    assert result.costs.total_cost_cents == 1_000_000 * 100_000_000


def test_solver_that_runs_out_of_deterministic_time_reports_unknown_not_a_plan() -> None:
    prob = problem([lot("L1", 10)], [request("r1", "A", 6)], [pair("L1", "r1")])

    result = solve(prob, SolveConfig(max_deterministic_time=1e-9))

    assert result.status == "UNKNOWN"
    assert result.decisions == ()
    assert result.stages[0].status == "UNKNOWN"
    assert any("before finding a solution" in w for w in result.warnings)
