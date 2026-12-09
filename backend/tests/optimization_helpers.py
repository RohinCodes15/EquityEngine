"""Synthetic fixtures and an independent result checker for the optimization tests.

Nothing here trusts the solver: verify_result recomputes every invariant from the Result
and the input Problem.
"""

import random
from collections import Counter
from collections.abc import Sequence

from app.optimization.models import (
    SCENARIO_TIERS,
    BudgetCents,
    DemandRequest,
    EligiblePair,
    EntityBudget,
    GeoTier,
    Problem,
    Scenario,
    SupplierOffer,
    SupplyLot,
    Tier,
)
from app.optimization.results import Result

SOLVED = ("OPTIMAL", "FEASIBLE")


def lot(lot_id: str, quantity: int, device_type: str = "ap") -> SupplyLot:
    return SupplyLot(lot_id=lot_id, device_type=device_type, quantity=quantity)


def request(
    request_id: str, entity_id: str, quantity: int, device_type: str = "ap"
) -> DemandRequest:
    return DemandRequest(
        request_id=request_id, entity_id=entity_id, device_type=device_type, quantity=quantity
    )


def pair(
    lot_id: str,
    request_id: str,
    tier: Tier = "candidate_current",
    cost: int | None = None,
    geo: GeoTier = "same_state",
    flags: tuple[str, ...] = (),
) -> EligiblePair:
    return EligiblePair(
        lot_id=lot_id,
        request_id=request_id,
        tier=tier,
        geo_tier=geo,
        flags=flags,
        unit_cost_cents=cost,
    )


def offer(
    offer_id: str, capacity: int, price: int | None, device_type: str = "ap"
) -> SupplierOffer:
    return SupplierOffer(
        offer_id=offer_id, device_type=device_type, capacity=capacity, unit_price_cents=price
    )


def problem(
    lots: Sequence[SupplyLot] = (),
    requests: Sequence[DemandRequest] = (),
    pairs: Sequence[EligiblePair] = (),
    offers: Sequence[SupplierOffer] = (),
    global_budget: BudgetCents | None = None,
    entity_budgets: dict[str, int] | None = None,
) -> Problem:
    return Problem(
        lots=tuple(lots),
        requests=tuple(requests),
        pairs=tuple(pairs),
        offers=tuple(offers),
        global_budget_cents=global_budget,
        entity_budgets=tuple(
            EntityBudget(entity_id=e, budget_cents=b)
            for e, b in sorted((entity_budgets or {}).items())
        ),
    )


def two_entity_one_lot(lot_qty: int = 10, each: int = 10, cost: int | None = None) -> Problem:
    """Entities A and B each want `each` units from one shared lot."""
    return problem(
        lots=[lot("L1", lot_qty)],
        requests=[request("r_a", "A", each), request("r_b", "B", each)],
        pairs=[pair("L1", "r_a", cost=cost), pair("L1", "r_b", cost=cost)],
    )


def random_problem(seed: int) -> Problem:
    """Seeded synthetic problem with mixed tiers, unknown costs, zero rows and offers."""
    rng = random.Random(seed)
    devices = ["ap", "switch"][: rng.randint(1, 2)]
    lots = [
        lot(f"L{i}", rng.choice([0, 1, 5, 10, 40]), rng.choice(devices))
        for i in range(rng.randint(1, 4))
    ]
    requests = [
        request(
            f"r{i:02d}", f"E{rng.randint(1, 3)}", rng.choice([0, 1, 3, 8, 25]), rng.choice(devices)
        )
        for i in range(rng.randint(2, 7))
    ]
    all_known = rng.random() < 0.5
    tiers: list[Tier] = ["verified_current", "candidate_current", "historical_replay"]
    pairs = [
        pair(
            a.lot_id,
            b.request_id,
            tier=rng.choice(tiers),
            geo=rng.choice(["same_state", "adjacent_state"]),
            cost=rng.randint(0, 500) if all_known or rng.random() < 0.6 else None,
        )
        for a in lots
        for b in requests
        if a.device_type == b.device_type and rng.random() < 0.7
    ]
    offers = [
        offer(
            f"O{i}",
            rng.choice([0, 4, 20]),
            rng.randint(0, 900) if all_known or rng.random() < 0.6 else None,
            rng.choice(devices),
        )
        for i in range(rng.randint(0, 2))
    ]
    budget = rng.choice([None, None, 0, 1_000, 100_000])
    return problem(lots, requests, pairs, offers, global_budget=budget)


def verify_result(prob: Problem, result: Result) -> None:
    """Recompute inventory, demand, offer, budget and cost accounting from the Result."""
    allowed = SCENARIO_TIERS[result.scenario]
    pairs = {(p.lot_id, p.request_id): p for p in prob.pairs if p.tier in allowed}
    offers = {o.offer_id: o for o in prob.offers}
    requests = {r.request_id: r for r in prob.requests}
    shipped: Counter[str] = Counter()
    bought: Counter[str] = Counter()
    received: Counter[str] = Counter()
    entity_spend: Counter[str] = Counter()
    known_cost = 0
    unknown_units = 0
    for d in result.decisions:
        assert d.quantity > 0
        received[d.request_id] += d.quantity
        if d.kind == "transfer":
            assert d.lot_id is not None
            source = pairs[(d.lot_id, d.request_id)]  # KeyError = decision off the eligible set
            assert d.tier == source.tier
            assert d.unit_cost_cents == source.unit_cost_cents
            shipped[d.lot_id] += d.quantity
        else:
            assert d.offer_id is not None
            source_offer = offers[d.offer_id]
            assert requests[d.request_id].device_type == source_offer.device_type
            assert d.unit_cost_cents == source_offer.unit_price_cents
            bought[d.offer_id] += d.quantity
        if d.unit_cost_cents is None:
            assert d.cost_cents is None
            unknown_units += d.quantity
        else:
            assert d.cost_cents == d.unit_cost_cents * d.quantity
            known_cost += d.cost_cents
            entity_spend[d.entity_id] += d.cost_cents

    for l in prob.lots:
        if l.quantity == 0:
            continue
        row = next(x for x in result.lots if x.lot_id == l.lot_id)
        assert shipped[l.lot_id] <= l.quantity
        assert row.shipped == shipped[l.lot_id]
        assert row.shipped + row.remaining == l.quantity
    for o in prob.offers:
        assert bought[o.offer_id] <= o.capacity
    unmet = {u.request_id: u.quantity for u in result.unmet}
    for r in prob.requests:
        if r.quantity == 0:
            assert r.request_id not in received and r.request_id not in unmet
            continue
        assert received[r.request_id] + unmet.get(r.request_id, 0) == r.quantity
    assert result.units_unmet == sum(unmet.values())
    assert result.units_transferred + result.units_purchased == sum(received.values())

    assert result.costs is not None
    assert result.costs.known_cost_cents == known_cost
    assert result.costs.units_with_unknown_cost == unknown_units
    assert result.costs.cost_complete == (unknown_units == 0)
    assert (result.costs.total_cost_cents is None) == (unknown_units > 0)
    if prob.global_budget_cents is not None:
        assert known_cost <= prob.global_budget_cents
        assert unknown_units == 0
    for b in prob.entity_budgets:
        assert entity_spend[b.entity_id] <= b.budget_cents


def unknown_cost_in_play(prob: Problem, scenario: Scenario) -> bool:
    """Independent reimplementation of "a cost in play is unknown" for the given scenario."""
    lots = {x.lot_id: x for x in prob.lots}
    requests = {x.request_id: x for x in prob.requests}
    wanted = {r.device_type for r in prob.requests if r.quantity > 0}
    for p in prob.pairs:
        live = lots[p.lot_id].quantity > 0 and requests[p.request_id].quantity > 0
        if live and p.tier in SCENARIO_TIERS[scenario] and p.unit_cost_cents is None:
            return True
    return any(
        o.unit_price_cents is None and o.capacity > 0 and o.device_type in wanted
        for o in prob.offers
    )
