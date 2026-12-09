"""Turn a solution into explainable output: decisions, unmet causes, inventory, costs.

Unmet causes are assigned by rules on the final plan, never from solver duals.
"""

from collections import Counter
from dataclasses import dataclass

from app.optimization.groups import GroupSummary, summarize_groups
from app.optimization.models import BPS_SCALE, DemandRequest, EligiblePair
from app.optimization.prepare import Prepared
from app.optimization.results import (
    CostSummary,
    Decision,
    LotInventory,
    OfferUsage,
    UnmetCause,
    UnmetRequest,
    ZeroSlackConstraint,
)
from app.optimization.solution import SolutionValues

FLOOR_FAMILY = "fairness_floor"
PERCENT = 100


@dataclass(frozen=True)
class ExplainOptions:
    floor_bps: int | None
    fairness_stage_ran: bool  # staged mode only
    cost_considered: bool  # cost stage ran, or the weighted cost term was included
    cost_stage_ran: bool


@dataclass(frozen=True)
class Explanation:
    decisions: tuple[Decision, ...]
    unmet: tuple[UnmetRequest, ...]
    lots: tuple[LotInventory, ...]
    offers: tuple[OfferUsage, ...]
    costs: CostSummary
    zero_slack: tuple[ZeroSlackConstraint, ...]
    groups: GroupSummary
    total_demand_units: int
    units_transferred: int
    units_purchased: int
    units_unmet: int


@dataclass(frozen=True)
class _Remaining:
    lots: dict[str, int]
    offers: dict[str, int]


def _slack(family: str, name: str, detail: str) -> ZeroSlackConstraint:
    return ZeroSlackConstraint(family=family, name=name, detail=detail)


def _cost(unit_cost: int | None, quantity: int) -> int | None:
    return None if unit_cost is None else unit_cost * quantity


def _cheapest_known(prices: list[int | None]) -> int | None:
    known = [p for p in prices if p is not None]
    return min(known) if known else None


def _reasons(
    prep: Prepared,
    request: DemandRequest,
    quantity: int,
    capped_by: str | None,
    unit_cost: int | None,
    kind: str,
    options: ExplainOptions,
    groups: GroupSummary,
) -> tuple[str, ...]:
    fill = f"{PERCENT * quantity / request.quantity:.1f}% of request"
    reasons = [f"fills {fill} ({quantity} of {request.quantity} units)"]
    if capped_by:
        reasons.append(capped_by)
    group = next(
        g
        for g in groups.groups
        if (g.entity_id, g.device_type) == (request.entity_id, request.device_type)
    )
    if options.fairness_stage_ran and group.serviceable and groups.min_fairness_bps is not None:
        reasons.append(
            f"fairness stage allocated for entity group ({request.entity_id}, "
            f"{request.device_type}); minimum guarantee {groups.min_fairness_bps} bps of reachable cap"
        )
    if options.cost_considered and not prep.any_unknown_cost and unit_cost is not None:
        alt_prices: list[int | None]
        if kind == "transfer":
            alt_prices = [
                o.unit_price_cents
                for o in prep.offers_in_play
                if o.device_type == request.device_type
            ]
            other = "purchase"
        else:
            alt_prices = [
                p.unit_cost_cents for p in prep.pairs if p.request_id == request.request_id
            ]
            other = "transfer"
        cheapest = _cheapest_known(alt_prices)
        if cheapest is not None and unit_cost < cheapest:
            reasons.append(f"cheaper than {other}: {unit_cost} vs {cheapest} cents per unit")
    return tuple(reasons)


def _decisions(
    prep: Prepared,
    values: SolutionValues,
    remaining: _Remaining,
    options: ExplainOptions,
    groups: GroupSummary,
) -> tuple[Decision, ...]:
    requests = prep.request_by_id
    pairs: dict[tuple[str, str], EligiblePair] = {(p.lot_id, p.request_id): p for p in prep.pairs}
    offers = {o.offer_id: o for o in prep.offers}
    out: list[Decision] = []
    for (lot_id, request_id), quantity in sorted(values.x.items()):
        if quantity == 0:
            continue
        pair, request = pairs[(lot_id, request_id)], requests[request_id]
        capped = "caps at lot quantity (lot fully shipped)" if remaining.lots[lot_id] == 0 else None
        out.append(
            Decision(
                kind="transfer",
                lot_id=lot_id,
                request_id=request_id,
                entity_id=request.entity_id,
                device_type=request.device_type,
                quantity=quantity,
                unit_cost_cents=pair.unit_cost_cents,
                cost_cents=_cost(pair.unit_cost_cents, quantity),
                tier=pair.tier,
                flags=pair.flags,
                reasons=_reasons(
                    prep,
                    request,
                    quantity,
                    capped,
                    pair.unit_cost_cents,
                    "transfer",
                    options,
                    groups,
                ),
            )
        )
    for (offer_id, request_id), quantity in sorted(values.y.items()):
        if quantity == 0:
            continue
        offer, request = offers[offer_id], requests[request_id]
        capped = "caps at offer capacity" if remaining.offers[offer_id] == 0 else None
        out.append(
            Decision(
                kind="purchase",
                offer_id=offer_id,
                request_id=request_id,
                entity_id=request.entity_id,
                device_type=request.device_type,
                quantity=quantity,
                unit_cost_cents=offer.unit_price_cents,
                cost_cents=_cost(offer.unit_price_cents, quantity),
                reasons=_reasons(
                    prep,
                    request,
                    quantity,
                    capped,
                    offer.unit_price_cents,
                    "purchase",
                    options,
                    groups,
                ),
            )
        )
    return tuple(out)


def _unmet_cause(
    prep: Prepared, request: DemandRequest, remaining: _Remaining, budget_left: int | None
) -> UnmetCause:
    options: list[tuple[int | None, int]] = [
        (p.unit_cost_cents, remaining.lots[p.lot_id])
        for p in prep.pairs
        if p.request_id == request.request_id
    ]
    options += [
        (o.unit_price_cents, remaining.offers[o.offer_id])
        for o in prep.offers_in_play
        if o.device_type == request.device_type
    ]
    if not options:
        return "no_eligible_option"
    live_costs = [cost for cost, left in options if left > 0]
    if not live_costs:
        return "supply_exhausted"
    cheapest = _cheapest_known(live_costs)
    if budget_left is not None and cheapest is not None and budget_left < cheapest:
        return "budget_at_limit"
    return "allocated_elsewhere"


def _zero_slack(
    prep: Prepared,
    remaining: _Remaining,
    spend: int,
    entity_spend: Counter[str],
    groups: GroupSummary,
    floor_bps: int | None,
) -> tuple[ZeroSlackConstraint, ...]:
    found: list[ZeroSlackConstraint] = []
    for lot in prep.lots:
        if remaining.lots[lot.lot_id] == 0:
            found.append(_slack("inventory", lot.lot_id, f"all {lot.quantity} units shipped"))
    for offer in prep.offers:
        if remaining.offers[offer.offer_id] == 0:
            found.append(_slack("offer_capacity", offer.offer_id, "capacity fully purchased"))
    if prep.global_budget_cents is not None and spend == prep.global_budget_cents:
        found.append(_slack("global_budget", "global_budget", f"spent {spend} cents"))
    for entity_id, budget in sorted(prep.entity_budgets.items()):
        if entity_spend[entity_id] == budget:
            found.append(
                _slack("entity_budget", f"entity_budget:{entity_id}", f"spent {budget} cents")
            )
    minimum = groups.min_fairness_bps
    if floor_bps is not None and minimum == floor_bps:
        found.append(_slack(FLOOR_FAMILY, FLOOR_FAMILY, f"minimum is {floor_bps} bps"))
    group_caps = {g.key: g.cap for g in prep.groups}
    if minimum is not None:
        for row in groups.groups:
            cap = group_caps[(row.entity_id, row.device_type)]
            if row.serviceable and BPS_SCALE * row.fulfilled_units == minimum * cap:
                found.append(
                    _slack(
                        "fairness",
                        f"fairness:{row.entity_id}|{row.device_type}",
                        f"group sits at the minimum of {minimum} bps",
                    )
                )
    return tuple(sorted(found, key=lambda z: (z.family, z.name)))


def explain_solution(
    prep: Prepared, values: SolutionValues, options: ExplainOptions
) -> Explanation:
    shipped: Counter[str] = Counter()
    bought: Counter[str] = Counter()
    for (lot_id, _), quantity in values.x.items():
        shipped[lot_id] += quantity
    for (offer_id, _), quantity in values.y.items():
        bought[offer_id] += quantity
    remaining = _Remaining(
        lots={lot.lot_id: lot.quantity - shipped[lot.lot_id] for lot in prep.lots},
        offers={o.offer_id: o.capacity - bought[o.offer_id] for o in prep.offers},
    )
    groups = summarize_groups(prep, values.u)
    decisions = _decisions(prep, values, remaining, options, groups)

    known_cost = sum(d.cost_cents or 0 for d in decisions)
    unknown_units = sum(d.quantity for d in decisions if d.unit_cost_cents is None)
    entity_spend: Counter[str] = Counter()
    for d in decisions:
        entity_spend[d.entity_id] += d.cost_cents or 0
    budget_limits = [
        prep.global_budget_cents - known_cost if prep.global_budget_cents is not None else None
    ]
    requests = prep.request_by_id
    unmet = []
    for request_id, quantity in sorted(values.u.items()):
        if quantity == 0:
            continue
        request = requests[request_id]
        entity_left = prep.entity_budgets.get(request.entity_id)
        limits = budget_limits + [
            None if entity_left is None else entity_left - entity_spend[request.entity_id]
        ]
        applicable = [v for v in limits if v is not None]
        budget_left = min(applicable) if applicable else None
        unmet.append(
            UnmetRequest(
                request_id=request_id,
                entity_id=request.entity_id,
                device_type=request.device_type,
                quantity=quantity,
                cause=_unmet_cause(prep, request, remaining, budget_left),
            )
        )

    complete = unknown_units == 0
    return Explanation(
        decisions=decisions,
        unmet=tuple(unmet),
        lots=tuple(
            LotInventory(
                lot_id=lot.lot_id,
                device_type=lot.device_type,
                quantity=lot.quantity,
                shipped=shipped[lot.lot_id],
                remaining=remaining.lots[lot.lot_id],
            )
            for lot in prep.lots
        ),
        offers=tuple(
            OfferUsage(
                offer_id=o.offer_id,
                device_type=o.device_type,
                capacity=o.capacity,
                purchased=bought[o.offer_id],
                remaining=remaining.offers[o.offer_id],
            )
            for o in prep.offers
        ),
        costs=CostSummary(
            known_cost_cents=known_cost,
            units_with_unknown_cost=unknown_units,
            cost_complete=complete,
            total_cost_cents=known_cost if complete else None,
            cost_stage_ran=options.cost_stage_ran,
        ),
        zero_slack=_zero_slack(
            prep, remaining, known_cost, entity_spend, groups, options.floor_bps
        ),
        groups=groups,
        total_demand_units=sum(r.quantity for r in prep.requests),
        units_transferred=sum(shipped.values()),
        units_purchased=sum(bought.values()),
        units_unmet=sum(values.u.values()),
    )
