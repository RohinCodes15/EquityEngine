"""The report meta: every declaration, definition and deviation, built from the plan that ran."""

from app.optimization.baselines import synthetic as syn
from app.optimization.baselines.report_meta import ALGORITHMS, METRICS
from app.optimization.sweeps import grids as g
from app.optimization.sweeps.costs import NOT_LIKE_FOR_LIKE
from app.optimization.sweeps.grids import ENGINE_RUNTIME_THRESHOLD_SECONDS
from app.optimization.sweeps.methods import (
    CORE_SPECS,
    fairness_sweep_specs,
)
from app.optimization.sweeps.real_data import REAL_COST_REASON, REAL_LABEL, WHATIF_LABEL

GENERATED_FOR_ASOF = "2026-12-09"  # the as_of date of data/matching/summary.json
RUNTIME_KEY_RULE = (
    "Every key whose name starts with 'runtime' holds a wall-clock value or a statement derived "
    "from one. Those keys are the only non-deterministic fields; everything else is byte-identical "
    "across runs."
)
NEW_METRICS: dict[str, str] = {
    "total_cost_cents": (
        "transfer_cost_cents + procurement_cost_cents of the decisions used; None when any used "
        "decision has an unknown unit cost (never 0 for unknown)."
    ),
    "savings_vs_all_purchase_cents": (
        "(units fulfilled valued at the cheapest known offer unit price of each request's device "
        "type, ignoring offer capacity and budgets) - total_cost_cents. Positive = cheaper than "
        "buying everything. None when the total cost is unknown or a fulfilled request's device "
        "type has no offer with a known price."
    ),
    "savings_vs_baseline": (
        "baseline total_cost_cents - method total_cost_cents, ALWAYS reported with the units "
        "difference and flagged '" + NOT_LIKE_FOR_LIKE + "' when units differ."
    ),
}


def reductions(plan: g.BenchmarkPlan) -> list[str]:
    """Every way this plan is smaller than the specification, computed from the plan."""
    found = list(plan.reductions)
    if len(plan.sweep_seeds) != g.SPEC_SEEDS_PER_POINT:
        found.append(
            f"sweeps 1-3 use {len(plan.sweep_seeds)} seeds per grid point instead of "
            f"{g.SPEC_SEEDS_PER_POINT}"
        )
    if len(plan.fairness_seeds) != g.SPEC_SEEDS_PER_POINT:
        found.append(
            f"the fairness-weights sweep uses {len(plan.fairness_seeds)} seeds instead of "
            f"{g.SPEC_SEEDS_PER_POINT} because a weighted solve with w_cost > 0 and w_fairness > 0 "
            "can use the whole deterministic-time limit; chosen from a runtime probe of one "
            "instance before any benchmark result existed"
        )
    for size in plan.scale_sizes:
        if len(size.seeds) != g.SPEC_SCALE_SEEDS:
            found.append(
                f"scale size {size.key} uses {len(size.seeds)} seeds instead of "
                f"{g.SPEC_SCALE_SEEDS} (one engine solve there can take about a minute)"
            )
    r = plan.repeats
    short = {
        "engine calls in sweeps 1-3": r.sweeps,
        "engine calls in the fairness-weights sweep": r.weight_grid,
        "engine calls at the larger scale sizes": r.scale_large,
    }
    for label, count in short.items():
        if count != g.SPEC_TIMING_REPEATS:
            found.append(
                f"runtime of {label} is the median of {count} call(s), not {g.SPEC_TIMING_REPEATS}; "
                "decisions are deterministic so only the runtime keys are affected"
            )
    return found


def _engine_settings() -> dict[str, object]:
    return {
        "max_deterministic_time": g.MAX_DETERMINISTIC_TIME,
        "random_seed": g.RANDOM_SEED,
        "workers": 1,
        "note": (
            "Pre-declared and fixed; every CP-SAT stage status is recorded and any non-OPTIMAL "
            "status is a failure case, never dropped."
        ),
    }


def _grids(plan: g.BenchmarkPlan) -> dict[str, object]:
    return {
        "base_regime": {
            "lot_supply_bps_of_demand": g.BASE_SUPPLY_BPS,
            "offer_capacity_bps_of_demand": g.BASE_OFFER_CAPACITY_BPS,
            "global_budget_bps_of_serve_all_cost": g.BASE_BUDGET_BPS,
            "transfer_cost_bps_of_generated": g.BASE_TRANSFER_BPS,
            "device_types": list(syn.DEVICE_TYPES),
            "scenario": syn.SCENARIO,
        },
        "budget_grid_bps": list(plan.budget_grid_bps),
        "supply_grid_bps": list(plan.supply_grid_bps),
        "transfer_multiplier_grid_bps": list(plan.transfer_grid_bps),
        "transport_budget_rule": (
            "the global budget stays fixed in cents at its value for the unscaled transfer costs, "
            "so transport cost is the only factor that moves; each point records the budget as a "
            "share of that point's own serve-all cost"
        ),
        "sweep_seeds": list(plan.sweep_seeds),
        "fairness_seeds": list(plan.fairness_seeds),
        "w_fulfillment": g.WEIGHT_FULFILLMENT,
        "w_cost_grid": list(plan.weight_cost_grid),
        "w_fairness_grid": list(plan.weight_fairness_grid),
        "priority_permutations": [list(p) for p in g.PRIORITY_PERMUTATIONS],
        "scale_sizes": [
            {"lots": s.lots, "requests": s.requests, "entities": s.entities, "seeds": list(s.seeds)}
            for s in plan.scale_sizes
        ],
        "whatif_percent_grid": list(plan.whatif_percent_grid),
        "instance_limits_sweeps": {
            "lots": syn.MAX_LOTS,
            "requests": syn.MAX_REQUESTS,
            "entities": syn.MAX_ENTITIES,
            "device_types": len(syn.DEVICE_TYPES),
        },
        "generator_parameters": {
            "lots_per_device_type": list(syn.LOTS_PER_DEVICE_TYPE),
            "requests": list(syn.REQUEST_COUNT),
            "entities": list(syn.ENTITY_COUNT),
            "request_quantity": list(syn.REQUEST_QUANTITY),
            "offers_per_device_type": list(syn.OFFERS_PER_DEVICE_TYPE),
            "pair_probability_bps": syn.PAIR_PROBABILITY_BPS,
            "same_state_bps": syn.SAME_STATE_BPS,
            "transfer_base_cents_by_geo_tier": dict(syn.TRANSFER_BASE_CENTS),
            "transfer_jitter_cents": syn.TRANSFER_JITTER_CENTS,
            "offer_price_cents": list(syn.OFFER_PRICE_CENTS),
        },
    }


def _statistics(plan: g.BenchmarkPlan) -> dict[str, object]:
    return {
        "bootstrap": (
            f"percentile bootstrap of the mean paired difference (engine - baseline): "
            f"{plan.bootstrap_resamples} resamples with replacement, a fresh "
            f"random.Random({g.BOOTSTRAP_SEED}) per comparison, interval = "
            f"{g.CI_LOWER_QUANTILE_BPS / 100}th and {g.CI_UPPER_QUANTILE_BPS / 100}th percentile "
            f"of the resampled means ({g.CI_LEVEL_PERCENT}% CI). All-equal differences give a "
            "degenerate interval at that value."
        ),
        "small_n_warning": (
            f"n per grid point is {len(plan.sweep_seeds)} (sweeps) and smaller for stress sizes "
            "and the fairness sweep: intervals describe these seeds and are wide."
        ),
        "verdict_rule": (
            "improves / loses when the 95% interval excludes 0 in the metric's favourable / "
            "unfavourable direction; tie when every paired difference is 0; otherwise "
            "inconclusive; not_comparable when no instance has both values."
        ),
        "number_format": (
            f"integers stay integers; other numbers are rounded to {g.DECIMAL_PLACES} decimal "
            "places from exact fractions; per-instance values keep exact 'p/q' strings."
        ),
        "paired_difference_sign": "engine value minus baseline value",
        "pooled_rule": (
            "the pooled verdict counts each unique synthetic instance of sweeps 1-3 once "
            "(the base instance appears in all three sweeps and is deduplicated by digest)."
        ),
    }


def _failure_rules() -> dict[str, str]:
    return {
        "violations": "the shared evaluator found a feasibility violation (always a bug)",
        "constraints_not_identical": "a method's received digest differs from the instance digest",
        "status_not_as_expected": (
            "baseline status != COMPLETED or engine status != OPTIMAL, unless the case declares "
            "another status"
        ),
        "engine_not_optimal": (
            "any engine status other than OPTIMAL is listed; 'expected' is true only when the "
            "case declared exactly that status (floor too high -> INFEASIBLE; all-unknown costs "
            "with a budget -> BUDGET_NOT_EVALUABLE)"
        ),
        "decisions_not_repeatable": "repeated calls returned different decisions",
        "expectation_failed": "a declared degenerate-case expectation did not hold",
        "engine_fewer_units_than_baseline": "an engine variant fulfilled fewer units than a baseline",
        "engine_cost_per_unit_above_cost_first": (
            "an engine variant's cost per fulfilled unit exceeds cost_first's"
        ),
        "runtime_threshold_exceeded": (
            f"an engine call took longer than {ENGINE_RUNTIME_THRESHOLD_SECONDS} seconds "
            "(runtime-derived, so listed under a runtime key)"
        ),
    }


def build_meta(plan: g.BenchmarkPlan) -> dict[str, object]:
    fairness_names = [s.name for s in fairness_sweep_specs(plan)]
    return {
        "title": "EquityEngine sensitivity analysis and stress tests against four baselines",
        "generated_for_asof": GENERATED_FOR_ASOF,
        "purpose": (
            "Show where the CP-SAT engine improves, ties or loses against four baselines when "
            "budget, inventory shortage, transportation cost and fairness weights vary, and how it "
            "behaves at scale and on degenerate cases. Every grid, seed set, config and metric "
            "definition was fixed in code before any result was computed; nothing was tuned "
            "afterwards."
        ),
        "data_kinds": {
            "synthetic": (
                "SYNTHETIC: every instance in synthetic_sweeps and synthetic_stress is generated "
                "by the seeded generator of the baseline benchmark. It is not real data and its "
                "prices and costs are not real prices."
            ),
            "real": REAL_LABEL + ". Costs and savings: " + REAL_COST_REASON + ".",
            "what_if": (
                WHATIF_LABEL + ": the real single lot's quantity is scaled; demand and eligible "
                "pairs are real; no cost is invented."
            ),
            "separation": (
                "real_data_historical, real_data_whatif and the synthetic sections are separate "
                "top-level sections and are never mixed or averaged together."
            ),
        },
        "honesty_rules": [
            "every method runs on the identical Problem and scenario",
            "metrics come from the shared evaluator, never from an algorithm's own numbers",
            "improvements, ties, losses, weaknesses and failure cases are reported unedited",
            (
                "budget with any unknown cost in play -> BUDGET_NOT_EVALUABLE, as in the "
                "baseline benchmark"
            ),
            "unknown costs are None with a reason, never 0",
        ],
        "algorithms": dict(ALGORITHMS),
        "methods": {
            "core": {s.name: s.describe() for s in CORE_SPECS},
            "fairness_weights_sweep": {s.name: s.describe() for s in fairness_sweep_specs(plan)},
            "fairness_sweep_method_names": fairness_names,
            "aliases": {
                "engine_default": "staged priority (fairness, fulfillment, cost)",
                "engine_fulfillment_first": "staged priority (fulfillment, cost, fairness)",
            },
            "weighted_name_format": "weighted_c<w_cost>_f<w_fairness> with w_fulfillment fixed",
        },
        "engine_settings": _engine_settings(),
        "grids": _grids(plan),
        "metrics": {
            "baseline_benchmark_definitions": dict(METRICS),
            "new_definitions": dict(NEW_METRICS),
            "directions": dict(g.PAIRED_METRICS),
            "direction_note": (
                "number_of_shipments and purchase_decisions use 'lower is better' (a contestable "
                "simplicity judgement). Cost metrics compare allocations that fulfil different "
                "numbers of units: lower cost can simply mean fewer units."
            ),
            "verdict_metrics": list(g.VERDICT_METRICS),
        },
        "statistics": _statistics(plan),
        "failure_rules": _failure_rules(),
        "constraint_verification_definition": (
            "constraints_identical is true for an instance only if every method's received "
            "digest equals the instance digest AND every method's allocation passes the shared "
            "evaluator with zero violations (the engine's decisions go through the same "
            "evaluator as the baselines')."
        ),
        "runtime_policy": {
            "rule": RUNTIME_KEY_RULE,
            "baseline_repeats": plan.repeats.baselines,
            "engine_repeats_sweeps": plan.repeats.sweeps,
            "engine_repeats_weight_grid": plan.repeats.weight_grid,
            "engine_repeats_scale_small": plan.repeats.scale_small,
            "engine_repeats_scale_large": plan.repeats.scale_large,
            "degenerate_repeats": plan.repeats.degenerate,
            "real_data_repeats": plan.repeats.real_data,
            "engine_runtime_threshold_seconds": ENGINE_RUNTIME_THRESHOLD_SECONDS,
        },
        "reductions_from_specification": reductions(plan),
    }


LIMITATIONS: tuple[str, ...] = (
    (
        "Synthetic instances are small, generated from author-chosen parameters, and are not real "
        "data or real prices. They show behaviour on these grids, not real-world performance."
    ),
    (
        "n per grid point is small, so every confidence interval is wide and describes only the "
        "seeds used; a verdict of 'inconclusive' is not evidence of equality."
    ),
    (
        "engine_default maximises the engine's own min_fairness_bps first, so that metric favours "
        "it by construction; jain_index and min_group_pct_of_demand are not optimised by any run."
    ),
    (
        "Cost metrics compare allocations that fulfil different numbers of units; lower total cost "
        "can simply mean fewer units. Pairwise savings always travel with the units difference."
    ),
    (
        "The weighted-mode grid uses unit-less weights with w_fulfillment fixed; results depend on "
        "the implied exchange rate between units, cents and basis points and say nothing about "
        "which weights a real owner would choose."
    ),
    (
        "Baselines are single-pass rules with no tuning; stronger heuristics may exist. Nothing "
        "here shows the engine is better than every possible baseline."
    ),
    (
        "A fixed deterministic-time limit decides whether large instances end OPTIMAL or FEASIBLE; "
        "a longer limit could prove optimality in more runs at a higher wall-clock cost."
    ),
    (
        "Runtimes are machine-dependent wall-clock values; baselines are pure Python while the "
        "engine builds and solves CP-SAT models, so they are not a like-for-like algorithmic "
        "comparison. Single-call timings are noisy."
    ),
    (
        "Real data has one lot and no prices, transfer costs, offers or budgets, so cost, savings "
        "and budget comparisons are impossible there; the what-if section scales the lot quantity "
        "only and is not real supply."
    ),
    (
        "Only global budgets are exercised; entity budgets are covered by unit tests only. "
        "Eligibility, tiers and geography come from prepare(), shared by every method, so "
        "matching quality is not evaluated."
    ),
)
