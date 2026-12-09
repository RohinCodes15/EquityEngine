"""Build the CP-SAT model for one prepared scenario.

Variables are created in sorted (lot_id, request_id) and (offer_id, request_id) order so the
model, and therefore the solve, is reproducible. Budget and floor constraints are guarded by
enforcement literals that are passed to the solver as assumptions, so an infeasible solve can
name the responsible constraint family.
"""

from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from app.optimization.models import BPS_SCALE, GEO_RANK, TIER_RANK
from app.optimization.prepare import Prepared

INT64_SAFE_LIMIT = 2**62
PURCHASE_TIER_RANK = len(TIER_RANK)  # purchases rank after every transfer tier (tie-break only)

FLOOR_NAME = "fairness_floor"
GLOBAL_BUDGET_NAME = "global_budget"
ENTITY_BUDGET_PREFIX = "entity_budget:"

Expr = cp_model.LinearExprT


class ModelTooLargeError(ValueError):
    """An objective or budget expression could exceed the safe integer range of CP-SAT."""


def ensure_magnitude(bound: int, what: str) -> None:
    if bound >= INT64_SAFE_LIMIT:
        raise ModelTooLargeError(
            f"{what} could reach {bound}, beyond the safe CP-SAT integer range {INT64_SAFE_LIMIT}; "
            "reduce quantities, unit costs or weights"
        )


@dataclass(frozen=True)
class SpendTerm:
    """One known-cost decision variable: cost in cents per unit, upper bound, owning entity."""

    unit_cost_cents: int
    var: cp_model.IntVar
    upper_bound: int
    entity_id: str


@dataclass(frozen=True)
class Built:
    model: cp_model.CpModel
    prep: Prepared
    x: dict[tuple[str, str], cp_model.IntVar]
    y: dict[tuple[str, str], cp_model.IntVar]
    u: dict[str, cp_model.IntVar]
    m: cp_model.IntVar
    spend_terms: tuple[SpendTerm, ...]
    assumptions: dict[str, cp_model.IntVar] = field(default_factory=dict)

    @property
    def all_vars(self) -> list[cp_model.IntVar]:
        return [*self.x.values(), *self.y.values(), *self.u.values(), self.m]

    def unmet_expr(self) -> Expr:
        return cp_model.LinearExpr.sum(list(self.u.values()))

    def cost_expr(self) -> Expr:
        """Known-cost spend. Equals total cost only when no cost in play is unknown."""
        ensure_magnitude(self.cost_bound(), "total cost in cents")
        return cp_model.LinearExpr.weighted_sum(
            [t.var for t in self.spend_terms], [t.unit_cost_cents for t in self.spend_terms]
        )

    def cost_bound(self) -> int:
        return sum(t.unit_cost_cents * t.upper_bound for t in self.spend_terms)


def _spend_terms(
    prep: Prepared,
    x: dict[tuple[str, str], cp_model.IntVar],
    y: dict[tuple[str, str], cp_model.IntVar],
) -> tuple[SpendTerm, ...]:
    requests = prep.request_by_id
    terms: list[SpendTerm] = []
    for pair in prep.pairs:
        if pair.unit_cost_cents is None:
            continue
        var = x[(pair.lot_id, pair.request_id)]
        entity = requests[pair.request_id].entity_id
        terms.append(SpendTerm(pair.unit_cost_cents, var, var.proto.domain[1], entity))
    prices = {o.offer_id: o.unit_price_cents for o in prep.offers_in_play}
    for (offer_id, request_id), var in y.items():
        price = prices[offer_id]
        if price is not None:
            entity = requests[request_id].entity_id
            terms.append(SpendTerm(price, var, var.proto.domain[1], entity))
    return tuple(terms)


def _add_budgets(
    model: cp_model.CpModel,
    prep: Prepared,
    terms: tuple[SpendTerm, ...],
    assumptions: dict[str, cp_model.IntVar],
) -> None:
    if not prep.budgets_set:
        return
    if prep.any_unknown_cost:
        raise ValueError("a budget cannot be modelled while a cost in play is unknown")

    def spend(subset: tuple[SpendTerm, ...]) -> Expr:
        ensure_magnitude(sum(t.unit_cost_cents * t.upper_bound for t in subset), "budget spend")
        return cp_model.LinearExpr.weighted_sum(
            [t.var for t in subset], [t.unit_cost_cents for t in subset]
        )

    if prep.global_budget_cents is not None:
        literal = model.new_bool_var(f"enforce:{GLOBAL_BUDGET_NAME}")
        model.add(spend(terms) <= prep.global_budget_cents).only_enforce_if(literal)
        assumptions[GLOBAL_BUDGET_NAME] = literal
    for entity_id in sorted(prep.entity_budgets):
        own = tuple(t for t in terms if t.entity_id == entity_id)
        name = f"{ENTITY_BUDGET_PREFIX}{entity_id}"
        literal = model.new_bool_var(f"enforce:{name}")
        model.add(spend(own) <= prep.entity_budgets[entity_id]).only_enforce_if(literal)
        assumptions[name] = literal


def build_model(prep: Prepared, floor_bps: int | None) -> Built:
    model = cp_model.CpModel()
    lots = prep.lot_by_id
    requests = prep.request_by_id

    x = {
        (p.lot_id, p.request_id): model.new_int_var(
            0,
            min(lots[p.lot_id].quantity, requests[p.request_id].quantity),
            f"x[{p.lot_id}|{p.request_id}]",
        )
        for p in prep.pairs
    }
    y = {
        (o.offer_id, r.request_id): model.new_int_var(
            0, min(o.capacity, r.quantity), f"y[{o.offer_id}|{r.request_id}]"
        )
        for o in prep.offers_in_play
        for r in prep.requests
        if r.device_type == o.device_type
    }
    u = {
        r.request_id: model.new_int_var(0, r.quantity, f"u[{r.request_id}]") for r in prep.requests
    }
    m = model.new_int_var(0, BPS_SCALE, "m_min_fairness_bps")

    by_lot: dict[str, list[cp_model.IntVar]] = {}
    by_request: dict[str, list[cp_model.IntVar]] = {}
    by_offer: dict[str, list[cp_model.IntVar]] = {}
    for (lot_id, request_id), var in x.items():
        by_lot.setdefault(lot_id, []).append(var)
        by_request.setdefault(request_id, []).append(var)
    for (offer_id, request_id), var in y.items():
        by_offer.setdefault(offer_id, []).append(var)
        by_request.setdefault(request_id, []).append(var)

    for lot in prep.lots:  # (1) inventory
        model.add(cp_model.LinearExpr.sum(by_lot.get(lot.lot_id, [])) <= lot.quantity)
    for r in prep.requests:  # (2) demand accounting
        supplied = cp_model.LinearExpr.sum(by_request.get(r.request_id, []))
        model.add(supplied + u[r.request_id] == r.quantity)
    for o in prep.offers_in_play:  # (3) offer capacity
        model.add(cp_model.LinearExpr.sum(by_offer.get(o.offer_id, [])) <= o.capacity)

    terms = _spend_terms(prep, x, y)
    assumptions: dict[str, cp_model.IntVar] = {}
    _add_budgets(model, prep, terms, assumptions)  # (4)

    serviceable = [g for g in prep.groups if g.serviceable]  # (5) fairness over (entity, type)
    for g in serviceable:
        unmet = cp_model.LinearExpr.sum([u[rid] for rid in g.request_ids])
        model.add(BPS_SCALE * (g.demand - unmet) >= g.cap * m)
    if not serviceable:
        model.add(m == BPS_SCALE)

    if floor_bps is not None:  # (6) optional hard floor, as an assumption
        literal = model.new_bool_var(f"enforce:{FLOOR_NAME}")
        model.add(m >= floor_bps).only_enforce_if(literal)
        assumptions[FLOOR_NAME] = literal

    if assumptions:
        model.add_assumptions(list(assumptions.values()))
    return Built(model, prep, x, y, u, m, terms, assumptions)


def tiebreak_objectives(built: Built) -> tuple[tuple[str, Expr], ...]:
    """Lexicographic tie-break: tier rank, then geography, then request_id order."""
    prep = built.prep
    request_index = {r.request_id: i for i, r in enumerate(prep.requests)}  # already sorted
    pair_by_key = {(p.lot_id, p.request_id): p for p in prep.pairs}
    transfers = list(built.x.items())
    tier = [(TIER_RANK[pair_by_key[k].tier], v) for k, v in transfers]
    tier += [(PURCHASE_TIER_RANK, v) for v in built.y.values()]
    geo = [(GEO_RANK[pair_by_key[k].geo_tier], v) for k, v in transfers]
    order = [(request_index[k[1]], v) for k, v in [*transfers, *built.y.items()]]

    def total(weighted: list[tuple[int, cp_model.IntVar]]) -> Expr:
        return cp_model.LinearExpr.weighted_sum([v for _, v in weighted], [w for w, _ in weighted])

    return (
        ("tiebreak_tier", total(tier)),
        ("tiebreak_geography", total(geo)),
        ("tiebreak_request_id", total(order)),
    )
