"""Hand-built SYNTHETIC problems for the degenerate stress cases (every number is hand-checkable).

All device types here are "access_point" unless stated. Nothing is real data or a real price.
"""

from collections.abc import Sequence

from app.optimization.baselines.synthetic import generate_problem
from app.optimization.models import (
    DemandRequest,
    EligiblePair,
    Problem,
    SupplierOffer,
    SupplyLot,
)
from app.optimization.sweeps.grids import base_regime

DEVICE = "access_point"
BASE_SEED = 1
UNKNOWN_BUDGET_CENTS = 5_000


def _lot(lot_id: str, quantity: int) -> SupplyLot:
    return SupplyLot(lot_id=lot_id, device_type=DEVICE, quantity=quantity)


def _request(request_id: str, entity_id: str, quantity: int) -> DemandRequest:
    return DemandRequest(
        request_id=request_id, entity_id=entity_id, device_type=DEVICE, quantity=quantity
    )


def _pair(lot_id: str, request_id: str, cost: int | None = 100) -> EligiblePair:
    return EligiblePair(
        lot_id=lot_id, request_id=request_id, tier="candidate_current", unit_cost_cents=cost
    )


def _offer(offer_id: str, capacity: int, price: int | None) -> SupplierOffer:
    return SupplierOffer(
        offer_id=offer_id, device_type=DEVICE, capacity=capacity, unit_price_cents=price
    )


def _all_pairs(
    lots: Sequence[SupplyLot], requests: Sequence[DemandRequest], cost: int
) -> tuple[EligiblePair, ...]:
    return tuple(_pair(lot.lot_id, r.request_id, cost) for lot in lots for r in requests)


def generated_base() -> Problem:
    """A generated balanced instance (seed 1) used by the three generator-based cases."""
    return generate_problem(base_regime("stress_base"), BASE_SEED)


def zero_supply() -> Problem:
    lots = (_lot("L1", 0), _lot("L2", 0))
    requests = tuple(_request(f"R{i}", f"E{(i + 1) // 2}", 10) for i in range(1, 7))
    return Problem(lots=lots, requests=requests, pairs=_all_pairs(lots, requests, 100))


def zero_offers() -> Problem:
    return generated_base().model_copy(update={"offers": ()})


def budget_zero() -> Problem:
    return generated_base().model_copy(update={"global_budget_cents": 0})


def all_unknown_costs_with_budget() -> Problem:
    base = generated_base()
    return base.model_copy(
        update={
            "pairs": tuple(p.model_copy(update={"unit_cost_cents": None}) for p in base.pairs),
            "offers": tuple(o.model_copy(update={"unit_price_cents": None}) for o in base.offers),
            "global_budget_cents": UNKNOWN_BUDGET_CENTS,
        }
    )


def single_huge_request() -> Problem:
    lots = (_lot("L1", 100), _lot("L2", 50))
    request = _request("R1", "A", 500)
    pairs = (_pair("L1", "R1", 100), _pair("L2", "R1", 150))
    return Problem(lots=lots, requests=(request,), pairs=pairs)


def many_tiny_requests() -> Problem:
    """40 one-unit requests, four per entity in blocks (R01-R04 -> E01, ...), one lot of 20."""
    lots = (_lot("L1", 20),)
    requests = tuple(_request(f"R{i:02d}", f"E{(i - 1) // 4 + 1:02d}", 1) for i in range(1, 41))
    return Problem(lots=lots, requests=requests, pairs=_all_pairs(lots, requests, 100))


def heavy_ties() -> Problem:
    """12 identical requests from 12 entities against one lot of 60 units, identical costs."""
    lots = (_lot("L1", 60),)
    requests = tuple(_request(f"R{i:02d}", f"E{i:02d}", 10) for i in range(1, 13))
    return Problem(lots=lots, requests=requests, pairs=_all_pairs(lots, requests, 100))


def _ten_requests() -> tuple[DemandRequest, ...]:
    return tuple(_request(f"R{i:02d}", f"E{(i + 1) // 2}", 10) for i in range(1, 11))


def supply_exceeds_demand() -> Problem:
    lots = (_lot("L1", 120), _lot("L2", 80))
    requests = _ten_requests()
    return Problem(
        lots=lots,
        requests=requests,
        offers=(_offer("O1", 1_000, 500),),
        pairs=_all_pairs(lots, requests, 100),
    )


def transfers_costlier_than_purchases() -> Problem:
    lots = (_lot("L1", 200),)
    requests = _ten_requests()
    return Problem(
        lots=lots,
        requests=requests,
        offers=(_offer("O1", 200, 200),),
        pairs=_all_pairs(lots, requests, 1_000),
    )


def two_entities_one_lot() -> Problem:
    """Entities A and B want 10 units each from one lot of 10: the best min fairness is 5000."""
    lots = (_lot("L1", 10),)
    requests = (_request("rA", "A", 10), _request("rB", "B", 10))
    return Problem(lots=lots, requests=requests, pairs=_all_pairs(lots, requests, 100))


def entities_with_zero_eligible_supply() -> Problem:
    """A and B can receive from the lot of 30; C has no eligible pair and no offer."""
    lots = (_lot("L1", 30),)
    requests = (_request("rA", "A", 20), _request("rB", "B", 20), _request("rC", "C", 20))
    pairs = (_pair("L1", "rA", 100), _pair("L1", "rB", 100))
    return Problem(lots=lots, requests=requests, pairs=pairs)
