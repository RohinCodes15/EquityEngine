"""Degenerate stress cases and their pre-declared expectations (checked by code).

Each expectation was derived by hand from the problem in stress_problems.py BEFORE any run and is
never edited to fit a result. A failed expectation is reported as a failure. All problems are
SYNTHETIC. Baselines have no fairness-floor concept; that is recorded as not applicable.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from app.optimization.baselines.metrics import Number, exact_json
from app.optimization.models import Problem
from app.optimization.sweeps import stress_problems as sp
from app.optimization.sweeps.methods import (
    BASELINE_NAMES,
    BASELINE_SPECS,
    CORE_SPECS,
    ENGINE_DEFAULT,
    ENGINE_DEFAULT_NAME,
    ENGINE_FULFILLMENT_FIRST,
    ENGINE_FULFILLMENT_FIRST_NAME,
    ENGINE_NAMES,
    MethodSpec,
    with_floor,
)
from app.optimization.sweeps.runner import InstanceRun

Check = Callable[[InstanceRun], tuple[bool, str]]
BNE = "BUDGET_NOT_EVALUABLE"
FLOOR_ABOVE_ACHIEVABLE_BPS = 6_000
FLOOR_AT_ACHIEVABLE_BPS = 5_000
LOT_USING = tuple(n for n in BASELINE_NAMES if n != "purchase_only")


@dataclass(frozen=True)
class Expectation:
    name: str
    check: Check


@dataclass(frozen=True)
class StressCase:
    name: str
    description: str
    problem: Problem
    specs: tuple[MethodSpec, ...]
    expectations: tuple[Expectation, ...]
    expected_status: Mapping[str, str] = field(default_factory=dict)
    floor_bps: int | None = None


def _value(inst: InstanceRun, method: str, metric: str) -> Number:
    return inst.runs[method].values()[metric]


def _shown(values: Mapping[str, Number]) -> dict[str, int | float | str | None]:
    """Detail text shows exact values the way the JSON does (integers, "p/q"), never a repr."""
    return {name: exact_json(value) for name, value in values.items()}


def all_methods_have_no_violations() -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        bad = {n: len(r.violations) for n, r in inst.runs.items() if r.violations}
        return not bad, f"methods with violations: {bad}"

    return Expectation("no_violations", check)


def metric_equals(methods: Sequence[str], metric: str, expected: Number) -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {m: _value(inst, m, metric) for m in methods}
        return all(v == expected for v in seen.values()), f"{metric} by method: {_shown(seen)}"

    return Expectation(f"{metric}_equals_{expected}_for_{'+'.join(methods)}", check)


def metric_is_none(methods: Sequence[str], metric: str) -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {m: _value(inst, m, metric) for m in methods}
        return all(v is None for v in seen.values()), f"{metric} by method: {_shown(seen)}"

    return Expectation(f"{metric}_is_none_for_{'+'.join(methods)}", check)


def statuses_are(expected: Mapping[str, str]) -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {m: inst.runs[m].status for m in expected}
        return seen == dict(expected), f"statuses: {seen}"

    return Expectation("statuses_are_as_declared", check)


def unmet_causes_are(method: str, expected: Mapping[str, int]) -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = dict(inst.runs[method].raw.unmet_causes)
        return seen == dict(expected), f"{method} unmet causes: {seen}"

    return Expectation(f"{method}_unmet_causes_are_{dict(expected)}", check)


def all_unmet_cause(cause: str) -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {n: dict(inst.runs[n].raw.unmet_causes) for n in ENGINE_NAMES}
        return all(set(c) <= {cause} for c in seen.values()), f"engine unmet causes: {seen}"

    return Expectation(f"every_engine_unmet_cause_is_{cause}", check)


def repeats_identical() -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {n: r.repeats_identical for n, r in inst.runs.items()}
        return all(v is True for v in seen.values()), f"repeats_identical: {seen}"

    return Expectation("repeated_calls_give_identical_decisions", check)


def engines_infeasible_with_floor() -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {
            n: (inst.runs[n].status, inst.runs[n].raw.infeasibility_constraints)
            for n in ENGINE_NAMES
        }
        ok = all(s == "INFEASIBLE" and "fairness_floor" in c for s, c in seen.values())
        return ok, f"engine (status, core): {seen}"

    return Expectation("engines_infeasible_and_core_names_fairness_floor", check)


def engines_meet_floor(floor_bps: int) -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {n: (inst.runs[n].status, _value(inst, n, "min_fairness_bps")) for n in ENGINE_NAMES}
        ok = all(s == "OPTIMAL" and v is not None and v >= floor_bps for s, v in seen.values())
        return ok, f"engine (status, min_fairness_bps): {seen}"

    return Expectation(f"engines_optimal_with_min_fairness_at_least_{floor_bps}", check)


def engine_fulfillment_first_is_unit_maximal() -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        engine = int(str(_value(inst, ENGINE_FULFILLMENT_FIRST_NAME, "units_fulfilled")))
        units = {b: int(str(_value(inst, b, "units_fulfilled"))) for b in BASELINE_NAMES}
        return all(engine >= u for u in units.values()), f"engine {engine} vs baselines {units}"

    return Expectation("engine_fulfillment_first_fulfils_at_least_every_baseline", check)


def savings_none_when_units_fulfilled() -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {
            n: (
                _value(inst, n, "units_fulfilled"),
                _value(inst, n, "savings_vs_all_purchase_cents"),
            )
            for n in inst.runs
        }
        ok = all(s is None for u, s in seen.values() if u)
        return ok, f"(units, savings) by method: {seen}"

    return Expectation("savings_is_none_without_an_offer_to_value_units", check)


def evaluator_budget_not_evaluable() -> Expectation:
    def check(inst: InstanceRun) -> tuple[bool, str]:
        seen = {n: r.budget_check for n, r in inst.runs.items()}
        return all(v == "not_evaluable" for v in seen.values()), f"budget_check: {seen}"

    return Expectation("evaluator_reports_budget_not_evaluable", check)


def _case(
    name: str,
    description: str,
    problem: Problem,
    checks: Sequence[Expectation],
    specs: tuple[MethodSpec, ...] = CORE_SPECS,
    expected_status: Mapping[str, str] | None = None,
    floor_bps: int | None = None,
) -> StressCase:
    return StressCase(
        name,
        description,
        problem,
        specs,
        (all_methods_have_no_violations(), *checks),
        expected_status or {},
        floor_bps,
    )


def core_names() -> list[str]:
    return [s.name for s in CORE_SPECS]


def _zero_everywhere() -> list[Expectation]:
    return [
        metric_equals(core_names(), "units_fulfilled", 0),
        metric_equals(core_names(), "fulfillment_bps", 0),
    ]


def _core_cases() -> tuple[StressCase, ...]:
    names = core_names()
    bne = {n: BNE for n in names}
    return (
        _case(
            "zero_supply",
            "Every lot has quantity 0 and there are no offers: everything stays unmet.",
            sp.zero_supply(),
            [
                *_zero_everywhere(),
                metric_is_none(names, "min_fairness_bps"),
                metric_is_none(names, "jain_index"),
                unmet_causes_are(ENGINE_DEFAULT_NAME, {"no_eligible_option": 6}),
                unmet_causes_are(ENGINE_FULFILLMENT_FIRST_NAME, {"no_eligible_option": 6}),
            ],
        ),
        _case(
            "zero_offers",
            "Generated balanced instance with every supplier offer removed.",
            sp.zero_offers(),
            [
                metric_equals(["purchase_only"], "units_fulfilled", 0),
                metric_equals(names, "purchase_decisions", 0),
                engine_fulfillment_first_is_unit_maximal(),
                savings_none_when_units_fulfilled(),
            ],
        ),
        _case(
            "budget_zero",
            "Generated balanced instance with a global budget of 0 cents (all costs positive).",
            sp.budget_zero(),
            [*_zero_everywhere(), all_unmet_cause("budget_at_limit")],
        ),
        _case(
            "all_unknown_costs_with_budget",
            "Every transfer cost and offer price is unknown and a global budget is set.",
            sp.all_unknown_costs_with_budget(),
            [
                statuses_are(bne),
                *_zero_everywhere(),
                evaluator_budget_not_evaluable(),
            ],
            expected_status=bne,
        ),
    )


def _shape_cases() -> tuple[StressCase, ...]:
    names = core_names()
    engines = list(ENGINE_NAMES)
    using = [*LOT_USING, *engines]
    return (
        _case(
            "single_huge_request",
            "One request of 500 units against 150 units of supply in two lots.",
            sp.single_huge_request(),
            [
                metric_equals(using, "units_fulfilled", 150),
                metric_equals(["purchase_only"], "units_fulfilled", 0),
                unmet_causes_are(ENGINE_DEFAULT_NAME, {"supply_exhausted": 1}),
            ],
        ),
        _case(
            "many_tiny_requests",
            "40 one-unit requests from 10 entities (blocks of 4) against 20 units.",
            sp.many_tiny_requests(),
            [
                metric_equals(using, "units_fulfilled", 20),
                metric_equals([ENGINE_DEFAULT_NAME], "min_fairness_bps", 5_000),
                metric_equals([ENGINE_DEFAULT_NAME], "jain_index", 1.0),
                metric_equals(["fcfs"], "min_fairness_bps", 0),
            ],
        ),
        _case(
            "heavy_ties",
            "12 identical requests from 12 entities, one lot of 60, identical costs.",
            sp.heavy_ties(),
            [
                metric_equals(using, "units_fulfilled", 60),
                metric_equals([ENGINE_DEFAULT_NAME], "min_fairness_bps", 5_000),
                metric_equals([ENGINE_DEFAULT_NAME], "jain_index", 1.0),
                repeats_identical(),
            ],
        ),
        _case(
            "supply_exceeds_demand",
            "Supply of 200 units and an offer of 1000 against a demand of 100 units.",
            sp.supply_exceeds_demand(),
            [
                metric_equals(names, "units_fulfilled", 100),
                metric_equals(names, "fulfillment_bps", 10_000),
                metric_equals(names, "min_fairness_bps", 10_000),
                metric_equals(names, "groups_with_zero_fulfillment", 0),
            ],
        ),
        _case(
            "transfers_costlier_than_purchases",
            "Transfers cost 1000 cents per unit, the offer 200 cents per unit.",
            sp.transfers_costlier_than_purchases(),
            [
                metric_equals(names, "units_fulfilled", 100),
                metric_equals(
                    ["cost_first", *engines, "purchase_only"], "total_cost_cents", 20_000
                ),
                metric_equals(["fcfs", "highest_need_first"], "total_cost_cents", 100_000),
                metric_equals(["cost_first"], "number_of_shipments", 0),
                metric_equals(["cost_first", *engines], "savings_vs_all_purchase_cents", 0),
                metric_equals(["fcfs"], "savings_vs_all_purchase_cents", -80_000),
            ],
        ),
    )


def _floored(bps: int) -> tuple[MethodSpec, ...]:
    return (
        *BASELINE_SPECS,
        with_floor(ENGINE_DEFAULT, bps),
        with_floor(ENGINE_FULFILLMENT_FIRST, bps),
    )


def _floor_cases() -> tuple[StressCase, ...]:
    above = FLOOR_ABOVE_ACHIEVABLE_BPS
    at = FLOOR_AT_ACHIEVABLE_BPS
    return (
        _case(
            "fairness_floor_above_achievable",
            f"Floor of {above} bps; the best achievable min fairness is 5000 bps.",
            sp.two_entities_one_lot(),
            [
                engines_infeasible_with_floor(),
                metric_equals(["fcfs", "cost_first", "highest_need_first"], "units_fulfilled", 10),
            ],
            specs=_floored(above),
            expected_status={n: "INFEASIBLE" for n in ENGINE_NAMES},
            floor_bps=above,
        ),
        _case(
            "fairness_floor_at_achievable_control",
            f"Control: floor of {at} bps equals the best achievable min fairness.",
            sp.two_entities_one_lot(),
            [engines_meet_floor(at)],
            specs=_floored(at),
            floor_bps=at,
        ),
        _case(
            "entities_with_zero_eligible_supply",
            "Entity C has no eligible pair and no offer; A and B share a lot of 30 units.",
            sp.entities_with_zero_eligible_supply(),
            [
                metric_equals(core_names(), "min_group_pct_of_demand", 0),
                metric_equals([ENGINE_DEFAULT_NAME], "min_fairness_bps", 7_500),
                metric_equals([ENGINE_DEFAULT_NAME], "groups_with_zero_fulfillment", 0),
                unmet_causes_are(
                    ENGINE_DEFAULT_NAME, {"no_eligible_option": 1, "supply_exhausted": 2}
                ),
            ],
        ),
    )


def degenerate_cases() -> tuple[StressCase, ...]:
    return (*_core_cases(), *_shape_cases(), *_floor_cases())
