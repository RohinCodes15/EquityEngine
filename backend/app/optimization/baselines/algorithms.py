"""The four baseline allocation algorithms.

All four are deterministic and pure. Each first calls prepare(problem, scenario), so empty rows,
the scenario/tier filter, eligible pairs, offers and budgets are exactly what the engine sees.
Every one respects lot stock, offer capacity, request demand, eligibility, device type and the
global and per-entity budgets. Budgets are spent in whole cents and an option is cut down to
floor(remaining budget / unit cost) units; unit cost 0 is free.

Budget rule (identical to the engine, applied uniformly to all four): if any budget is set and
any cost in play (pair unit cost or offer price) is unknown, the outcome is BUDGET_NOT_EVALUABLE
with no decisions. Without a budget, unknown costs are allowed and simply not counted.

No baseline is handicapped: fcfs, cost_first and highest_need_first use transfers and purchases;
purchase_only is purchase-only by definition.
"""

from collections.abc import Sequence

from app.optimization.baselines.ledger import Ledger, Option, OptionBook, build_options
from app.optimization.baselines.outcome import (
    ALGORITHM_NAMES,
    BUDGET_NOT_EVALUABLE_WARNING,
    COST_FIRST,
    FCFS,
    HIGHEST_NEED_FIRST,
    NO_COST_RANKING_WARNING,
    PURCHASE_ONLY,
    BaselineOutcome,
)
from app.optimization.models import Problem, Scenario
from app.optimization.prepare import Prepared, prepare

INVENTORY_IGNORED_WARNING = "purchase_only ignores every lot by definition; inventory is not used"


def _blocked(prep: Prepared, algorithm: str) -> BaselineOutcome | None:
    if prep.budgets_set and prep.any_unknown_cost:
        return BaselineOutcome(
            algorithm=algorithm,
            status="BUDGET_NOT_EVALUABLE",
            warnings=(*prep.warnings, BUDGET_NOT_EVALUABLE_WARNING),
        )
    return None


def _arrival_order(
    problem: Problem, prep: Prepared, arrival_order: Sequence[str] | None
) -> tuple[str, ...]:
    """The explicit order, else problem.requests as given. Validated, then limited to live rows."""
    declared = (
        tuple(arrival_order)
        if arrival_order is not None
        else tuple(r.request_id for r in problem.requests)
    )
    known = {r.request_id for r in problem.requests}
    unknown = sorted(set(declared) - known)
    if unknown:
        raise ValueError(f"arrival order names unknown request(s): {unknown}")
    if len(set(declared)) != len(declared):
        raise ValueError("arrival order has duplicate request ids")
    live = {r.request_id for r in prep.requests}
    order = tuple(rid for rid in declared if rid in live)
    missing = sorted(live - set(order))
    if missing:
        raise ValueError(f"arrival order is missing request(s): {missing}")
    return order


def _serve_in_order(
    prep: Prepared, order: Sequence[str], algorithm: str, rule: str, use_lots: bool
) -> BaselineOutcome:
    """Serve each request as far as possible before the next: transfers, then purchases."""
    book = build_options(prep)
    ledger = Ledger(prep)
    total = len(order)
    for position, request_id in enumerate(order, start=1):
        label = f"{rule} (position {position} of {total})"
        options: tuple[Option, ...] = (
            *(book.transfers.get(request_id, ()) if use_lots else ()),
            *book.purchases[request_id],
        )
        for option in options:
            if ledger.request_left(request_id) == 0:
                break
            ledger.allocate(option, label)
    return _completed(prep, algorithm, ledger)


def _completed(
    prep: Prepared, algorithm: str, ledger: Ledger, extra: Sequence[str] = ()
) -> BaselineOutcome:
    return BaselineOutcome(
        algorithm=algorithm,
        status="COMPLETED",
        decisions=ledger.decisions,
        warnings=(*prep.warnings, *extra),
    )


def fcfs(
    problem: Problem, scenario: Scenario, arrival_order: Sequence[str] | None = None
) -> BaselineOutcome:
    """First-come-first-served.

    Requests are processed in an explicit arrival order (a sequence of request_ids; default =
    the order of problem.requests as given). Each request is served as far as possible before
    the next: transfers first, from eligible lots ordered by (tier rank, geography rank,
    lot_id), then purchases from offers of the same device type ordered by (known price
    ascending, unknown last, offer_id).
    """
    prep = prepare(problem, scenario)
    blocked = _blocked(prep, FCFS)
    if blocked is not None:
        return blocked
    order = _arrival_order(problem, prep, arrival_order)
    return _serve_in_order(prep, order, FCFS, "fcfs arrival order", use_lots=True)


def highest_need_first(problem: Problem, scenario: Scenario) -> BaselineOutcome:
    """Highest-need-first.

    Need = units requested. Requests are processed by (-quantity, request_id) and each is served
    fully before the next, exactly like fcfs (same source ordering, transfers then purchases).
    """
    prep = prepare(problem, scenario)
    blocked = _blocked(prep, HIGHEST_NEED_FIRST)
    if blocked is not None:
        return blocked
    ranked = sorted(prep.requests, key=lambda r: (-r.quantity, r.request_id))
    order = tuple(r.request_id for r in ranked)
    return _serve_in_order(prep, order, HIGHEST_NEED_FIRST, "highest need first", use_lots=True)


def _cost_key(option: Option) -> tuple[bool, int, int, int, str, str]:
    cost = option.unit_cost_cents
    return (
        cost is None,
        cost or 0,
        option.tier_rank,
        option.geo_rank,
        option.request.request_id,
        option.source_id,
    )


def _ranked_options(book: OptionBook) -> list[Option]:
    return sorted(book.all_options, key=_cost_key)


def cost_first(problem: Problem, scenario: Scenario) -> BaselineOutcome:
    """Cost-first greedy.

    Builds every (request, source) option: transfer pairs and offers of the request's device
    type. Sorts by (unit cost ascending with unknown LAST, tier rank, geography rank, request_id,
    source id). Offers rank after every transfer tier and geography (tier rank 3, geography rank
    2), so a transfer wins an exact cost tie against an offer. Allocates in that order
    min(request remaining, source remaining, affordable units). When every cost is unknown the
    order falls back to the tie-break keys and a warning is recorded.
    """
    prep = prepare(problem, scenario)
    blocked = _blocked(prep, COST_FIRST)
    if blocked is not None:
        return blocked
    ranked = _ranked_options(build_options(prep))
    ledger = Ledger(prep)
    for option in ranked:
        ledger.allocate(option, "cost first: ranked by unit cost, unknown last")
    all_unknown = bool(ranked) and all(o.unit_cost_cents is None for o in ranked)
    extra = (NO_COST_RANKING_WARNING,) if all_unknown else ()
    return _completed(prep, COST_FIRST, ledger, extra)


def purchase_only(
    problem: Problem, scenario: Scenario, arrival_order: Sequence[str] | None = None
) -> BaselineOutcome:
    """Purchase-only.

    Ignores every lot (inventory is NOT used). Processes requests in the same arrival order as
    fcfs and buys only from offers ordered by (known price ascending, unknown last, offer_id),
    within budgets. Reports inventory_unused_units = all lot units.
    """
    prep = prepare(problem, scenario)
    blocked = _blocked(prep, PURCHASE_ONLY)
    if blocked is not None:
        return blocked
    order = _arrival_order(problem, prep, arrival_order)
    served = _serve_in_order(prep, order, PURCHASE_ONLY, "purchase only", use_lots=False)
    return served.model_copy(
        update={
            "warnings": (*served.warnings, INVENTORY_IGNORED_WARNING),
            "inventory_unused_units": sum(lot.quantity for lot in prep.lots),
        }
    )


def run_baseline(
    name: str, problem: Problem, scenario: Scenario, arrival_order: Sequence[str] | None
) -> BaselineOutcome:
    """Dispatch by name. The arrival order is used only by fcfs and purchase_only."""
    if name == FCFS:
        return fcfs(problem, scenario, arrival_order)
    if name == PURCHASE_ONLY:
        return purchase_only(problem, scenario, arrival_order)
    if name == COST_FIRST:
        return cost_first(problem, scenario)
    if name == HIGHEST_NEED_FIRST:
        return highest_need_first(problem, scenario)
    raise ValueError(f"unknown baseline {name!r}; choose from {list(ALGORITHM_NAMES)}")
