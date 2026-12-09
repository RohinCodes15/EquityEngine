"""Seeded SYNTHETIC scenario generator for the benchmark.

Everything here is generated, NOT real data and NOT real prices. All parameters are module
constants fixed before any result was seen and are copied into the report. Each instance is
built from random.Random(seed) only, so the same (regime, seed) always gives the same Problem.

Per device type: lot supply is lot_supply_bps of that type's demand and offer capacity is
offer_capacity_bps of it, both split into integer parts. The global budget is a share of the
cost of serving all demand at known prices (see serve_all_cost_cents).
"""

import random
from dataclasses import dataclass

from app.optimization.models import (
    BPS_SCALE,
    DemandRequest,
    EligiblePair,
    GeoTier,
    Problem,
    Scenario,
    SupplierOffer,
    SupplyLot,
    Tier,
)

DEVICE_TYPES: tuple[str, ...] = ("access_point", "switch")
SCENARIO: Scenario = "current"
LOTS_PER_DEVICE_TYPE = (3, 6)
REQUEST_COUNT = (24, 40)
ENTITY_COUNT = (5, 10)
REQUEST_QUANTITY = (5, 80)
OFFERS_PER_DEVICE_TYPE = (2, 3)
WEIGHT_RANGE = (1, 10)
PAIR_PROBABILITY_BPS = 7_000
SAME_STATE_BPS = 7_000
PAIR_TIERS: tuple[Tier, ...] = ("verified_current", "candidate_current")
TRANSFER_BASE_CENTS: dict[GeoTier, int] = {"same_state": 100, "adjacent_state": 300}
TRANSFER_JITTER_CENTS = 50
OFFER_PRICE_CENTS = (200, 600)

MAX_LOTS = 12
MAX_REQUESTS = 40
MAX_ENTITIES = 10


@dataclass(frozen=True)
class Regime:
    name: str
    supply_bps: int  # total lot units as basis points of demand
    offer_capacity_bps: int  # total offer capacity as basis points of demand
    budget_bps_of_serve_all_cost: int
    budget_label: str


REGIMES: tuple[Regime, ...] = (
    Regime(
        "scarce_supply", 2_500, 5_000, 20_000, "generous: 200% of the cost of serving all demand"
    ),
    Regime("balanced", 6_000, 4_000, 8_000, "moderate: 80% of the cost of serving all demand"),
    Regime(
        "budget_constrained", 4_000, 6_000, 3_000, "tight: 30% of the cost of serving all demand"
    ),
)


IntRange = tuple[int, int]


@dataclass(frozen=True)
class GeneratorOverrides:
    """Optional generator parameters. Every default reproduces the original generator exactly.

    transfer_cost_bps scales every transfer unit cost AFTER the budget is computed, so a global
    budget stays fixed in cents while transfer costs move (10_000 = x1, 0 = free transfers).
    The ranges replace the module-level (min, max) ranges for one call.
    """

    transfer_cost_bps: int = BPS_SCALE
    device_types: tuple[str, ...] = DEVICE_TYPES
    lots_per_device_type: IntRange = LOTS_PER_DEVICE_TYPE
    request_count: IntRange = REQUEST_COUNT
    entity_count: IntRange = ENTITY_COUNT
    offers_per_device_type: IntRange = OFFERS_PER_DEVICE_TYPE

    def __post_init__(self) -> None:
        if self.transfer_cost_bps < 0:
            raise ValueError(f"transfer_cost_bps must be >= 0, got {self.transfer_cost_bps}")
        if not self.device_types:
            raise ValueError("device_types must not be empty")
        for name in ("lots_per_device_type", "request_count", "entity_count"):
            low, high = getattr(self, name)
            if not 1 <= low <= high:
                raise ValueError(f"{name} must satisfy 1 <= low <= high, got {(low, high)}")
        low, high = self.offers_per_device_type
        if not 0 <= low <= high:
            raise ValueError(
                f"offers_per_device_type must satisfy 0 <= low <= high, got {(low, high)}"
            )


DEFAULT_OVERRIDES = GeneratorOverrides()


def _apportion(total: int, parts: int, rng: random.Random) -> list[int]:
    """Split total into `parts` positive integers by random weights (largest remainder)."""
    if total <= 0 or parts <= 0:
        return []
    parts = min(parts, total)
    weights = [rng.randint(*WEIGHT_RANGE) for _ in range(parts)]
    spare = total - parts
    weight_sum = sum(weights)
    shares = [spare * w // weight_sum for w in weights]
    order = sorted(range(parts), key=lambda i: (-(spare * weights[i] % weight_sum), i))
    for index in order[: spare - sum(shares)]:
        shares[index] += 1
    return [1 + share for share in shares]


def _requests(rng: random.Random, o: GeneratorOverrides) -> list[DemandRequest]:
    n_entities = rng.randint(*o.entity_count)
    return [
        DemandRequest(
            request_id=f"R{i:02d}",
            entity_id=f"E{rng.randint(1, n_entities):02d}",
            device_type=rng.choice(o.device_types),
            quantity=rng.randint(*REQUEST_QUANTITY),
        )
        for i in range(1, rng.randint(*o.request_count) + 1)
    ]


def _lots(
    rng: random.Random, demand: dict[str, int], regime: Regime, o: GeneratorOverrides
) -> list[SupplyLot]:
    lots: list[SupplyLot] = []
    for device_type in o.device_types:
        count = rng.randint(*o.lots_per_device_type)
        total = demand.get(device_type, 0) * regime.supply_bps // BPS_SCALE
        for quantity in _apportion(total, count, rng):
            lots.append(
                SupplyLot(
                    lot_id=f"L{len(lots) + 1:02d}", device_type=device_type, quantity=quantity
                )
            )
    return lots


def _pairs(
    rng: random.Random, lots: list[SupplyLot], requests: list[DemandRequest]
) -> list[EligiblePair]:
    pairs: list[EligiblePair] = []
    for lot in lots:
        for request in requests:
            if lot.device_type != request.device_type:
                continue
            if rng.randrange(BPS_SCALE) >= PAIR_PROBABILITY_BPS:
                continue
            geo: GeoTier = (
                "same_state" if rng.randrange(BPS_SCALE) < SAME_STATE_BPS else "adjacent_state"
            )
            pairs.append(
                EligiblePair(
                    lot_id=lot.lot_id,
                    request_id=request.request_id,
                    tier=rng.choice(PAIR_TIERS),
                    geo_tier=geo,
                    unit_cost_cents=TRANSFER_BASE_CENTS[geo]
                    + rng.randint(0, TRANSFER_JITTER_CENTS),
                )
            )
    return pairs


def _offers(
    rng: random.Random, demand: dict[str, int], regime: Regime, o: GeneratorOverrides
) -> list[SupplierOffer]:
    offers: list[SupplierOffer] = []
    for device_type in o.device_types:
        count = rng.randint(*o.offers_per_device_type)
        total = demand.get(device_type, 0) * regime.offer_capacity_bps // BPS_SCALE
        for capacity in _apportion(total, count, rng):
            offers.append(
                SupplierOffer(
                    offer_id=f"O{len(offers) + 1:02d}",
                    device_type=device_type,
                    capacity=capacity,
                    unit_price_cents=rng.randint(*OFFER_PRICE_CENTS),
                )
            )
    return offers


def serve_all_cost_cents(problem: Problem) -> int:
    """Cost of serving all demand at known prices, ignoring capacities and budgets: for each
    request, quantity times the cheapest known unit cost among its eligible pairs and the offers
    of its device type. Requests with no known option contribute 0."""
    pair_costs: dict[str, list[int]] = {}
    for pair in problem.pairs:
        if pair.unit_cost_cents is not None:
            pair_costs.setdefault(pair.request_id, []).append(pair.unit_cost_cents)
    total = 0
    for request in problem.requests:
        prices = list(pair_costs.get(request.request_id, []))
        prices += [
            o.unit_price_cents
            for o in problem.offers
            if o.device_type == request.device_type and o.unit_price_cents is not None
        ]
        if prices:
            total += request.quantity * min(prices)
    return total


def _scaled_pairs(
    pairs: tuple[EligiblePair, ...], transfer_cost_bps: int
) -> tuple[EligiblePair, ...]:
    if transfer_cost_bps == BPS_SCALE:
        return pairs
    return tuple(
        p.model_copy(
            update={"unit_cost_cents": (p.unit_cost_cents or 0) * transfer_cost_bps // BPS_SCALE}
        )
        for p in pairs
    )


def generate_problem(
    regime: Regime, seed: int, overrides: GeneratorOverrides = DEFAULT_OVERRIDES
) -> Problem:
    """One SYNTHETIC instance. Requests keep their generation order (problem order).

    With the default overrides the output is identical to the original generator. The budget is
    always computed from the unscaled transfer costs (see GeneratorOverrides)."""
    rng = random.Random(seed)
    requests = _requests(rng, overrides)
    demand: dict[str, int] = {}
    for request in requests:
        demand[request.device_type] = demand.get(request.device_type, 0) + request.quantity
    lots = _lots(rng, demand, regime, overrides)
    pairs = _pairs(rng, lots, requests)
    offers = _offers(rng, demand, regime, overrides)
    unbudgeted = Problem(
        lots=tuple(lots), requests=tuple(requests), offers=tuple(offers), pairs=tuple(pairs)
    )
    budget = serve_all_cost_cents(unbudgeted) * regime.budget_bps_of_serve_all_cost // BPS_SCALE
    return unbudgeted.model_copy(
        update={
            "global_budget_cents": budget,
            "pairs": _scaled_pairs(unbudgeted.pairs, overrides.transfer_cost_bps),
        }
    )


def instance_facts(problem: Problem) -> dict[str, int]:
    """Shape of an instance, computed from the Problem alone, for the report."""
    demand = sum(r.quantity for r in problem.requests)
    supply = sum(lot.quantity for lot in problem.lots)
    return {
        "n_lots": len(problem.lots),
        "n_requests": len(problem.requests),
        "n_entities": len({r.entity_id for r in problem.requests}),
        "n_offers": len(problem.offers),
        "n_pairs": len(problem.pairs),
        "total_demand_units": demand,
        "total_lot_units": supply,
        "total_offer_capacity": sum(o.capacity for o in problem.offers),
        "lot_supply_bps_of_demand": BPS_SCALE * supply // demand,
        "serve_all_cost_cents": serve_all_cost_cents(problem),
        "global_budget_cents": problem.global_budget_cents or 0,
    }
