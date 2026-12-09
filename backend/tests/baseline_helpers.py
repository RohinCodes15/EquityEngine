"""Fixtures and an independent checker for the baseline tests (synthetic data only).

verify_outcome recomputes every invariant from the decisions and the input Problem; it does not
use the evaluator under test.
"""

import random
from collections import Counter

from optimization_helpers import problem, random_problem, unknown_cost_in_play

from app.optimization.baselines.outcome import BaselineOutcome
from app.optimization.models import SCENARIO_TIERS, Problem, Scenario
from app.optimization.results import Decision

SEEDS = list(range(40))


def random_baseline_problem(seed: int) -> Problem:
    """random_problem plus per-entity budgets, rebuilt through problem() so it is validated."""
    base = random_problem(seed)
    rng = random.Random(10_000 + seed)
    entities = sorted({r.entity_id for r in base.requests})
    chosen = [e for e in entities if rng.random() < 0.5]
    budgets = {e: rng.choice([0, 300, 5_000]) for e in chosen}
    return problem(
        base.lots,
        base.requests,
        base.pairs,
        base.offers,
        global_budget=base.global_budget_cents,
        entity_budgets=budgets,
    )


def scenario_for(seed: int) -> Scenario:
    return "current" if seed % 3 else "historical_replay"


def budget_blocked(prob: Problem, scenario: Scenario) -> bool:
    budget_set = prob.global_budget_cents is not None or bool(prob.entity_budgets)
    return budget_set and unknown_cost_in_play(prob, scenario)


def verify_outcome(prob: Problem, scenario: Scenario, outcome: BaselineOutcome) -> None:
    """Inventory, offer capacity, demand, eligibility, budgets, recomputed from decisions."""
    allowed = SCENARIO_TIERS[scenario]
    pairs = {(p.lot_id, p.request_id): p for p in prob.pairs if p.tier in allowed}
    offers = {o.offer_id: o for o in prob.offers}
    requests = {r.request_id: r for r in prob.requests}
    shipped: Counter[str] = Counter()
    bought: Counter[str] = Counter()
    received: Counter[str] = Counter()
    entity_spend: Counter[str] = Counter()
    seen: set[tuple[str | None, str | None, str]] = set()
    spend = 0
    for d in outcome.decisions:
        assert d.quantity > 0
        key = (d.lot_id, d.offer_id, d.request_id)
        assert key not in seen
        seen.add(key)
        received[d.request_id] += d.quantity
        if d.kind == "transfer":
            assert d.lot_id is not None and d.offer_id is None
            source = pairs[(d.lot_id, d.request_id)]
            assert d.unit_cost_cents == source.unit_cost_cents
            shipped[d.lot_id] += d.quantity
        else:
            assert d.offer_id is not None and d.lot_id is None
            offer = offers[d.offer_id]
            assert offer.device_type == requests[d.request_id].device_type
            assert d.unit_cost_cents == offer.unit_price_cents
            bought[d.offer_id] += d.quantity
        _check_cost(d)
        if d.cost_cents is not None:
            spend += d.cost_cents
            entity_spend[d.entity_id] += d.cost_cents
    for lot in prob.lots:
        assert shipped[lot.lot_id] <= lot.quantity
    for offer in prob.offers:
        assert bought[offer.offer_id] <= offer.capacity
    for request in prob.requests:
        assert received[request.request_id] <= request.quantity
    if prob.global_budget_cents is not None:
        assert spend <= prob.global_budget_cents
    for budget in prob.entity_budgets:
        assert entity_spend[budget.entity_id] <= budget.budget_cents


def _check_cost(d: Decision) -> None:
    if d.unit_cost_cents is None:
        assert d.cost_cents is None
    else:
        assert d.cost_cents == d.unit_cost_cents * d.quantity


def triples(outcome: BaselineOutcome) -> list[tuple[str, str, int]]:
    """(source id, request id, quantity) in decision order, for exact-allocation assertions."""
    return [(d.lot_id or d.offer_id or "", d.request_id, d.quantity) for d in outcome.decisions]
