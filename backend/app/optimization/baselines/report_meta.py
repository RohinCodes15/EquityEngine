"""Declared rules, definitions and limitations written into the report (pre-declared text)."""

from collections.abc import Sequence

from app.optimization.baselines import synthetic as syn
from app.optimization.baselines.aggregate import METRIC_DIRECTIONS
from app.optimization.models import Objective

GENERATED_FOR_ASOF = "2026-12-09"  # the as_of date of data/matching/summary.json

ALGORITHMS: dict[str, str] = {
    "fcfs": (
        "First-come-first-served. Requests in an explicit arrival order (default: the order of "
        "problem.requests). Each request is served as far as possible before the next: transfers "
        "from eligible lots ordered by (tier rank, geography rank, lot_id), then purchases from "
        "offers of the same device type ordered by (known price ascending, unknown last, "
        "offer_id), within budgets."
    ),
    "cost_first": (
        "Cost-first greedy. All (request, source) options sorted by (unit cost ascending with "
        "unknown LAST, tier rank, geography rank, request_id, source id); each gets min(request "
        "remaining, source remaining, affordable units). Offers rank after every transfer tier "
        "(tier rank 3, geography rank 2). With all costs unknown the order falls back to the "
        "tie-break keys and a warning is recorded."
    ),
    "highest_need_first": (
        "Requests ordered by (-quantity, request_id), need = units requested; each is served "
        "fully before the next exactly like fcfs (same source ordering, transfers then purchases)."
    ),
    "purchase_only": (
        "Ignores every lot (inventory is not used). Requests in the same arrival order as fcfs; "
        "buys only from offers ordered by (known price ascending, unknown last, offer_id), within "
        "budgets. Reports inventory_unused_units."
    ),
}

METRICS: dict[str, str] = {
    "units_fulfilled": "Units allocated across all decisions.",
    "total_demand_units": "Sum of request quantities after prepare() drops empty rows.",
    "fulfillment_bps": "10000 * units_fulfilled // total_demand_units (integer floor).",
    "min_fairness_bps": (
        "Engine definition: min over serviceable groups (requester entity, device type; cap > 0) "
        "of 10000 * fulfilled // cap, using prepare()'s groups. None if no serviceable group."
    ),
    "min_group_pct_of_demand": (
        "Exact percent: min over ALL groups, unserviceable groups included, of 100 * fulfilled / "
        "group demand. Rendered as an integer or an exact 'p/q' string."
    ),
    "min_group_bps_of_demand": "The same minimum in basis points, integer floor (companion key).",
    "jain_index": (
        "Allocation-fairness metric: Jain index (sum x)^2 / (n * sum x^2) over serviceable "
        "groups' fulfilled/cap ratios x, rounded to 6 places. None if all ratios are zero or "
        "there is no serviceable group."
    ),
    "groups_with_zero_fulfillment": "Serviceable groups that received 0 units.",
    "number_of_shipments": "Transfer decisions (one per lot-request pair used).",
    "purchase_decisions": "Purchase decisions (one per offer-request pair used).",
    "units_transferred": "Units moved by transfer decisions.",
    "units_purchased": "Units bought by purchase decisions.",
    "inventory_unused_units": "Total lot units minus units shipped.",
    "transfer_cost_cents": (
        "Transportation/transfer cost: sum of known transfer decision costs. The data model has "
        "one per-pair unit cost, so transportation/transfer cost = pair unit cost x quantity. "
        "None when transfer decisions exist but none has a known cost; 0 with "
        "transfer_cost_complete true only when there is no transfer decision."
    ),
    "transfer_cost_complete": "False if any transfer decision has an unknown cost.",
    "procurement_cost_cents": (
        "Sum of known purchase decision costs (offer unit price x quantity). Same None/0 rule as "
        "transfer_cost_cents."
    ),
    "procurement_cost_complete": "False if any purchase decision has an unknown cost.",
    "units_with_unknown_cost": "Units in decisions whose unit cost is unknown (not counted in cost).",
    "cost_per_fulfilled_unit_cents": (
        "(transfer + procurement cost) / units_fulfilled as an exact fraction; only when both "
        "cost totals are complete and units_fulfilled > 0, else None."
    ),
    "runtime_seconds_median": (
        "Median of repeated perf_counter timings around the algorithm call only (it includes "
        "prepare(); evaluation is excluded). The only non-deterministic fields."
    ),
}

JUDGEMENT_CALLS: tuple[str, ...] = (
    (
        "Budget rule is applied uniformly to all four baselines and the engine: any budget with any "
        "unknown cost in play (pair or offer, after the scenario filter) gives BUDGET_NOT_EVALUABLE "
        "and no decisions, even for purchase_only, which never uses pair costs."
    ),
    (
        "In cost_first, offers rank after every transfer tier and geography, so a transfer wins an "
        "exact cost tie against an offer."
    ),
    (
        "Cost of serving all demand (used for the synthetic budgets) = sum over requests of quantity "
        "times the cheapest known unit cost among the request's eligible pairs and offers of its "
        "device type, ignoring capacities and budgets."
    ),
    (
        "Directions for number_of_shipments and purchase_decisions are 'lower is better' (fewer "
        "logistics operations); this is a contestable simplicity judgement declared before running."
    ),
    "A feasibility violation by any run aborts the benchmark; it is never scored.",
    (
        "Stored metrics are integers or exact fractions ('p/q' strings); Jain index and runtimes are "
        "the only floats."
    ),
)

LIMITATIONS: tuple[str, ...] = (
    (
        "Real data has one lot (216 units) and no prices, transfer costs, offers or budgets, so cost "
        "and budget comparisons are impossible there; only quantity and fairness metrics are "
        "comparable and they describe thin spreading of 216 units over many requests."
    ),
    (
        "Synthetic instances are small, generated from author-chosen parameters, and are not real "
        "data or real prices. Results show behaviour on these regimes, not real-world performance."
    ),
    (
        "engine_default maximises the engine's own min_fairness_bps first, so that metric favours "
        "it by construction. jain_index and min_group_pct_of_demand are not optimised by any run."
    ),
    (
        "Cost metrics compare allocations that fulfil different numbers of units; lower total cost "
        "can simply mean fewer units. cost_per_fulfilled_unit_cents only partly corrects for this."
    ),
    (
        "Per-instance win/tie/loss counts ignore magnitude; read them together with the aggregates. "
        "There are 20 instances per regime and no significance test was run."
    ),
    (
        "Baselines are single-pass rules with no tuning; stronger heuristics may exist. Nothing here "
        "shows the engine is better than every possible baseline."
    ),
    (
        "Runtimes are machine-dependent medians; baselines are pure Python while the engine builds "
        "and solves CP-SAT models, so runtimes are not a like-for-like algorithmic comparison."
    ),
    (
        "Only global budgets are exercised by the synthetic regimes; entity budgets are covered by "
        "unit tests only."
    ),
    (
        "Eligibility, tiers and geography are taken as given from prepare(); the engine and the "
        "baselines share the same pairs, so matching quality is not evaluated."
    ),
)


def build_meta(
    seeds: Sequence[int],
    regimes: Sequence[syn.Regime],
    repeats: int,
    engine_configs: dict[str, tuple[Objective, ...]],
) -> dict[str, object]:
    return {
        "title": "EquityEngine solver versus four baseline allocation algorithms",
        "generated_for_asof": GENERATED_FOR_ASOF,
        "purpose": (
            "Compare the CP-SAT engine against simple baselines on identical inputs, scored by "
            "one independent evaluator. Every rule below was fixed before any run; baselines and "
            "engine configs were not tuned after seeing results."
        ),
        "synthetic_statement": (
            "SYNTHETIC: every instance in the synthetic section is generated by a seeded "
            "generator. It is not real data and its prices and costs are not real prices."
        ),
        "real_data_statement": (
            "Real data (loader.load_problem) has no prices, no transfer costs, no offers and no "
            "budgets, so every cost is unknown. Cost metrics are None (unknown), or 0 with a "
            "complete flag only where no decision of that kind exists (0 means no such decision "
            "was made, not a known price). Cost and budget comparisons are impossible on real "
            "data. purchase_only fulfils 0 there because there are no offers."
        ),
        "common_rules": [
            (
                "Every algorithm calls prepare(problem, scenario) first: same scenario/tier filter, "
                "pairs, offers and budgets as the engine."
            ),
            (
                "Respected by all: lot inventory, offer capacity, request demand, eligible pairs "
                "only, same device type for offers, global and per-entity budgets in whole cents."
            ),
            "Budget set + any unknown cost in play -> BUDGET_NOT_EVALUABLE, no decisions.",
            "No budget: unknown costs allowed; their units are reported, never costed as 0.",
        ],
        "algorithms": ALGORITHMS,
        "engine_configs": {
            name: {
                "mode": "staged",
                "priority": list(priority),
                "other": "SolveConfig defaults (deterministic time 60, seed 1, one worker)",
            }
            for name, priority in engine_configs.items()
        },
        "metrics": {
            name: {"definition": text, "direction": METRIC_DIRECTIONS.get(name)}
            for name, text in METRICS.items()
        },
        "comparison_rule": (
            "Per instance and metric, an engine config 'wins' if strictly better in the metric's "
            "direction, 'ties' if equal, 'loses' if strictly worse; a one-sided None is "
            "'not_comparable' and both None is a tie. Runtime is never compared. "
            "baseline_beats_engine lists every metric with at least one loss, mechanically."
        ),
        "real_data_arrival_order": (
            "fcfs and purchase_only use demand_requests.csv request_date ascending (date only), "
            "ties broken by request_id; pre-declared, read by the harness."
        ),
        "runtime_policy": f"median of {repeats} repeats of the algorithm call only",
        "seeds": list(seeds),
        "repeats": repeats,
        "regimes": [
            {
                "name": r.name,
                "lot_supply_bps_of_demand": r.supply_bps,
                "offer_capacity_bps_of_demand": r.offer_capacity_bps,
                "global_budget_bps_of_serve_all_cost": r.budget_bps_of_serve_all_cost,
                "budget": r.budget_label,
            }
            for r in regimes
        ],
        "generator_parameters": {
            "device_types": list(syn.DEVICE_TYPES),
            "scenario": syn.SCENARIO,
            "lots_per_device_type": list(syn.LOTS_PER_DEVICE_TYPE),
            "requests": list(syn.REQUEST_COUNT),
            "entities": list(syn.ENTITY_COUNT),
            "request_quantity": list(syn.REQUEST_QUANTITY),
            "offers_per_device_type": list(syn.OFFERS_PER_DEVICE_TYPE),
            "pair_probability_bps": syn.PAIR_PROBABILITY_BPS,
            "same_state_bps": syn.SAME_STATE_BPS,
            "pair_tiers": list(syn.PAIR_TIERS),
            "transfer_base_cents_by_geo_tier": dict(syn.TRANSFER_BASE_CENTS),
            "transfer_jitter_cents": syn.TRANSFER_JITTER_CENTS,
            "offer_price_cents": list(syn.OFFER_PRICE_CENTS),
            "limits": {
                "lots": syn.MAX_LOTS,
                "requests": syn.MAX_REQUESTS,
                "entities": syn.MAX_ENTITIES,
            },
        },
        "judgement_calls": list(JUDGEMENT_CALLS),
    }
