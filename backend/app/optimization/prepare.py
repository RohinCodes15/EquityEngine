"""Normalise a validated Problem for one scenario.

Drops empty rows (with warnings), keeps only the pair tiers allowed in the scenario, sorts
everything so variable order is deterministic, and derives the fairness groups.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from app.optimization.models import (
    SCENARIO_TIERS,
    DemandRequest,
    EligiblePair,
    Problem,
    Scenario,
    SupplierOffer,
    SupplyLot,
)


@dataclass(frozen=True)
class Group:
    """Fairness group g = (requester entity, device type); never sums different devices."""

    entity_id: str
    device_type: str
    request_ids: tuple[str, ...]
    demand: int
    cap: int

    @property
    def serviceable(self) -> bool:
        return self.cap > 0

    @property
    def key(self) -> tuple[str, str]:
        return (self.entity_id, self.device_type)


@dataclass(frozen=True)
class Prepared:
    scenario: Scenario
    lots: tuple[SupplyLot, ...]
    requests: tuple[DemandRequest, ...]
    offers: tuple[SupplierOffer, ...]
    pairs: tuple[EligiblePair, ...]
    global_budget_cents: int | None
    entity_budgets: Mapping[str, int]
    groups: tuple[Group, ...]
    warnings: tuple[str, ...]

    @property
    def request_by_id(self) -> dict[str, DemandRequest]:
        return {r.request_id: r for r in self.requests}

    @property
    def lot_by_id(self) -> dict[str, SupplyLot]:
        return {lot.lot_id: lot for lot in self.lots}

    @property
    def offers_in_play(self) -> tuple[SupplierOffer, ...]:
        wanted = {r.device_type for r in self.requests}
        return tuple(o for o in self.offers if o.device_type in wanted)

    @property
    def unknown_cost_pairs(self) -> tuple[EligiblePair, ...]:
        return tuple(p for p in self.pairs if p.unit_cost_cents is None)

    @property
    def unknown_cost_offers(self) -> tuple[SupplierOffer, ...]:
        return tuple(o for o in self.offers_in_play if o.unit_price_cents is None)

    @property
    def any_unknown_cost(self) -> bool:
        return bool(self.unknown_cost_pairs or self.unknown_cost_offers)

    @property
    def budgets_set(self) -> tuple[str, ...]:
        names = ["global_budget"] if self.global_budget_cents is not None else []
        return tuple(names + [f"entity_budget:{e}" for e in sorted(self.entity_budgets)])


def _id_list(ids: list[str], limit: int = 5) -> str:
    shown = ", ".join(ids[:limit])
    return f"{shown}, ... ({len(ids)} total)" if len(ids) > limit else shown


def _build_groups(
    requests: tuple[DemandRequest, ...],
    lots: tuple[SupplyLot, ...],
    offers: tuple[SupplierOffer, ...],
    pairs: tuple[EligiblePair, ...],
) -> tuple[Group, ...]:
    lot_qty = {lot.lot_id: lot.quantity for lot in lots}
    offer_cap: Counter[str] = Counter()
    for offer in offers:
        offer_cap[offer.device_type] += offer.capacity
    lots_by_request: dict[str, set[str]] = {}
    for pair in pairs:
        lots_by_request.setdefault(pair.request_id, set()).add(pair.lot_id)
    members: dict[tuple[str, str], list[DemandRequest]] = {}
    for request in requests:
        members.setdefault((request.entity_id, request.device_type), []).append(request)
    groups = []
    for (entity_id, device_type), rows in sorted(members.items()):
        demand = sum(r.quantity for r in rows)
        reachable_lots = set().union(*(lots_by_request.get(r.request_id, set()) for r in rows))
        reachable = sum(lot_qty[lot_id] for lot_id in reachable_lots)
        cap = min(demand, reachable + offer_cap[device_type])
        ids = tuple(sorted(r.request_id for r in rows))
        groups.append(Group(entity_id, device_type, ids, demand, cap))
    return tuple(groups)


def prepare(problem: Problem, scenario: Scenario) -> Prepared:
    warnings: list[str] = []
    empty_lots = sorted(lot.lot_id for lot in problem.lots if lot.quantity == 0)
    empty_requests = sorted(r.request_id for r in problem.requests if r.quantity == 0)
    empty_offers = sorted(o.offer_id for o in problem.offers if o.capacity == 0)
    for label, ids in (
        ("lot(s) with quantity 0", empty_lots),
        ("request(s) with quantity 0", empty_requests),
        ("offer(s) with capacity 0", empty_offers),
    ):
        if ids:
            warnings.append(f"Filtered out {len(ids)} {label}: {_id_list(ids)}.")

    lots = tuple(sorted((x for x in problem.lots if x.quantity > 0), key=lambda x: x.lot_id))
    requests = tuple(
        sorted((x for x in problem.requests if x.quantity > 0), key=lambda x: x.request_id)
    )
    offers = tuple(sorted((x for x in problem.offers if x.capacity > 0), key=lambda x: x.offer_id))

    lot_ids = {lot.lot_id for lot in lots}
    request_ids = {r.request_id for r in requests}
    allowed = SCENARIO_TIERS[scenario]
    out_of_scenario: Counter[str] = Counter()
    pairs_kept = []
    for pair in problem.pairs:
        if pair.lot_id not in lot_ids or pair.request_id not in request_ids:
            continue
        if pair.tier not in allowed:
            out_of_scenario[pair.tier] += 1
            continue
        pairs_kept.append(pair)
    for tier, count in sorted(out_of_scenario.items()):
        warnings.append(f"Excluded {count} {tier} pair(s) because scenario is {scenario}.")
    pairs = tuple(sorted(pairs_kept, key=lambda p: (p.lot_id, p.request_id)))

    wanted_types = {r.device_type for r in requests}
    in_play = tuple(o for o in offers if o.device_type in wanted_types)
    groups = _build_groups(requests, lots, in_play, pairs)
    return Prepared(
        scenario=scenario,
        lots=lots,
        requests=requests,
        offers=offers,
        pairs=pairs,
        global_budget_cents=problem.global_budget_cents,
        entity_budgets={b.entity_id: b.budget_cents for b in problem.entity_budgets},
        groups=groups,
        warnings=tuple(warnings),
    )
