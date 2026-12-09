"""One independent evaluator for every algorithm, the engine included.

Input is the Prepared problem and a list of decisions. Nothing an algorithm reports about
itself is trusted: entity, device type and unit cost are taken from the request and the source,
and a decision that disagrees with them is a violation. Metrics are returned only for a
feasible allocation (no violations).

Conservation (shipped + remaining = lot quantity, allocated + unmet = demand) holds by
construction here, because remaining and unmet are derived as quantity minus allocated; the
checks that can fail are therefore the over-shipping, over-buying and over-filling ones.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.optimization.baselines.metrics import Charge, Metrics, compute_metrics, exact_json
from app.optimization.models import DemandRequest, EligiblePair, SupplierOffer
from app.optimization.prepare import Prepared
from app.optimization.results import Decision

__all__ = ["BudgetCheck", "Evaluation", "evaluate", "exact_json"]

BudgetCheck = Literal["not_set", "checked", "not_evaluable"]


@dataclass(frozen=True)
class Evaluation:
    violations: tuple[str, ...]
    budgets: BudgetCheck
    metrics: Metrics | None


@dataclass(frozen=True)
class _Index:
    """Lookup tables built once per evaluation."""

    scenario: str
    requests: dict[str, DemandRequest]
    pairs: dict[tuple[str, str], EligiblePair]
    offers: dict[str, SupplierOffer]
    lot_device: dict[str, str]


def _index(prep: Prepared) -> _Index:
    return _Index(
        scenario=prep.scenario,
        requests=prep.request_by_id,
        pairs={(p.lot_id, p.request_id): p for p in prep.pairs},
        offers={o.offer_id: o for o in prep.offers},
        lot_device={lot.lot_id: lot.device_type for lot in prep.lots},
    )


def _common_problems(label: str, d: Decision, request: DemandRequest) -> list[str]:
    found: list[str] = []
    if d.quantity <= 0:
        found.append(f"{label}: non-positive quantity {d.quantity}")
    if d.entity_id != request.entity_id:
        found.append(f"{label}: entity {d.entity_id!r} != request entity {request.entity_id!r}")
    if d.device_type != request.device_type:
        found.append(
            f"{label}: device type {d.device_type!r} != request device type {request.device_type!r}"
        )
    return found


def _cost_problems(label: str, d: Decision, unit_cost: int | None) -> list[str]:
    found: list[str] = []
    if d.unit_cost_cents != unit_cost:
        found.append(f"{label}: unit cost {d.unit_cost_cents} != source unit cost {unit_cost}")
    expected = None if unit_cost is None else unit_cost * d.quantity
    if d.cost_cents != expected:
        found.append(f"{label}: cost_cents {d.cost_cents} != {expected}")
    return found


def _transfer(
    label: str, d: Decision, request: DemandRequest, idx: _Index
) -> tuple[list[str], Charge | None]:
    if d.lot_id is None or d.offer_id is not None:
        return [f"{label}: a transfer needs a lot_id and no offer_id"], None
    pair = idx.pairs.get((d.lot_id, d.request_id))
    if pair is None:
        found = [
            (
                f"{label}: ({d.lot_id}, {d.request_id}) is not an eligible pair "
                f"in scenario {idx.scenario}"
            )
        ]
        return found, None
    found = _cost_problems(label, d, pair.unit_cost_cents)
    if idx.lot_device[d.lot_id] != request.device_type:
        found.append(f"{label}: lot {d.lot_id} device type differs from the request's")
    if d.tier != pair.tier:
        found.append(f"{label}: tier {d.tier} != pair tier {pair.tier}")
    charge = Charge(
        d.request_id, request.entity_id, "transfer", d.lot_id, d.quantity, pair.unit_cost_cents
    )
    return found, charge


def _purchase(
    label: str, d: Decision, request: DemandRequest, idx: _Index
) -> tuple[list[str], Charge | None]:
    if d.offer_id is None or d.lot_id is not None:
        return [f"{label}: a purchase needs an offer_id and no lot_id"], None
    offer = idx.offers.get(d.offer_id)
    if offer is None:
        return [f"{label}: unknown offer {d.offer_id!r}"], None
    found = _cost_problems(label, d, offer.unit_price_cents)
    if offer.device_type != request.device_type:
        found.append(
            f"{label}: offer {offer.offer_id} device type {offer.device_type!r} != request "
            f"device type {request.device_type!r}"
        )
    charge = Charge(
        d.request_id, request.entity_id, "purchase", d.offer_id, d.quantity, offer.unit_price_cents
    )
    return found, charge


def _resolve(decisions: Sequence[Decision], idx: _Index) -> tuple[list[str], list[Charge]]:
    violations: list[str] = []
    charges: list[Charge] = []
    seen: set[tuple[str, str, str]] = set()
    for position, d in enumerate(decisions):
        label = f"decision #{position}"
        request = idx.requests.get(d.request_id)
        if request is None:
            violations.append(f"{label}: unknown request {d.request_id!r}")
            continue
        problems = _common_problems(label, d, request)
        resolver = _transfer if d.kind == "transfer" else _purchase
        extra, charge = resolver(label, d, request, idx)
        problems += extra
        key = (d.kind, d.lot_id or d.offer_id or "", d.request_id)
        if key in seen:
            problems.append(f"{label}: duplicate decision for {d.kind} {key[1]} -> {key[2]}")
        seen.add(key)
        violations += problems
        if charge is not None and d.quantity > 0:
            charges.append(charge)
    return violations, charges


def _capacity_violations(prep: Prepared, charges: list[Charge]) -> list[str]:
    shipped: Counter[str] = Counter()
    bought: Counter[str] = Counter()
    received: Counter[str] = Counter()
    for c in charges:
        (shipped if c.kind == "transfer" else bought)[c.source_id] += c.quantity
        received[c.request_id] += c.quantity
    found = [
        f"lot {lot.lot_id}: shipped {shipped[lot.lot_id]} exceeds quantity {lot.quantity}"
        for lot in prep.lots
        if shipped[lot.lot_id] > lot.quantity
    ]
    found += [
        f"offer {o.offer_id}: purchased {bought[o.offer_id]} exceeds capacity {o.capacity}"
        for o in prep.offers
        if bought[o.offer_id] > o.capacity
    ]
    found += [
        f"request {r.request_id}: allocated {received[r.request_id]} exceeds demand {r.quantity}"
        for r in prep.requests
        if received[r.request_id] > r.quantity
    ]
    return found


def _budget_violations(prep: Prepared, charges: list[Charge]) -> tuple[BudgetCheck, list[str]]:
    if not prep.budgets_set:
        return "not_set", []
    if prep.any_unknown_cost:
        return "not_evaluable", []
    total = sum(c.quantity * (c.unit_cost_cents or 0) for c in charges)
    found: list[str] = []
    if prep.global_budget_cents is not None and total > prep.global_budget_cents:
        found.append(f"global budget: spend {total} exceeds {prep.global_budget_cents}")
    spend: Counter[str] = Counter()
    for c in charges:
        spend[c.entity_id] += c.quantity * (c.unit_cost_cents or 0)
    for entity_id, budget in sorted(prep.entity_budgets.items()):
        if spend[entity_id] > budget:
            found.append(f"entity budget {entity_id}: spend {spend[entity_id]} exceeds {budget}")
    return "checked", found


def evaluate(prep: Prepared, decisions: Sequence[Decision]) -> Evaluation:
    """Validate feasibility, then compute metrics (only when there are no violations)."""
    violations, charges = _resolve(decisions, _index(prep))
    violations += _capacity_violations(prep, charges)
    budgets, budget_found = _budget_violations(prep, charges)
    violations += budget_found
    metrics = None if violations else compute_metrics(prep, charges)
    return Evaluation(violations=tuple(violations), budgets=budgets, metrics=metrics)
