"""Runner, failure detection and identical-constraint verification on a hand-calculated instance."""

from dataclasses import replace

import pytest
from sweeps_helpers import small_priced_problem

from app.optimization.sweeps.failures import (
    Context,
    FailureCase,
    detect_failures,
    detect_runtime_exceedances,
    summarize_failures,
)
from app.optimization.sweeps.grids import ENGINE_RUNTIME_THRESHOLD_SECONDS
from app.optimization.sweeps.methods import (
    CORE_SPECS,
    ENGINE_DEFAULT_NAME,
    ENGINE_FULFILLMENT_FIRST_NAME,
    ENGINE_NAMES,
    MethodSpec,
    weighted_spec,
)
from app.optimization.sweeps.runner import (
    InstanceRun,
    Timing,
    decisions_digest,
    run_instance,
)
from app.optimization.sweeps.verification import summarize_verification, verify_instance

SERVE_ALL_COST_CENTS = 3_500
ALL_PURCHASE_VALUE_CENTS = 5_000
QUALITY_ENGINES = ENGINE_NAMES


@pytest.fixture(scope="module")
def instance() -> InstanceRun:
    return run_instance(small_priced_problem(), "current", CORE_SPECS, None, Timing(2, 2))


def context() -> Context:
    return Context("test", "point", 1, QUALITY_ENGINES)


def with_run(instance: InstanceRun, name: str, **changes: object) -> InstanceRun:
    runs = dict(instance.runs)
    runs[name] = replace(runs[name], **changes)  # type: ignore[arg-type]
    return replace(instance, runs=runs)


def test_every_method_runs_and_has_metrics(instance: InstanceRun) -> None:
    assert set(instance.runs) == {s.name for s in CORE_SPECS}
    for run in instance.runs.values():
        assert run.violations == ()
        assert run.metrics is not None
        assert run.costs is not None


def test_engines_serve_all_twenty_units_at_the_hand_calculated_cost(instance: InstanceRun) -> None:
    for name in ENGINE_NAMES:
        values = instance.runs[name].values()
        assert instance.runs[name].status == "OPTIMAL"
        assert values["units_fulfilled"] == 20
        assert values["fulfillment_bps"] == 10_000
        assert values["total_cost_cents"] == SERVE_ALL_COST_CENTS
        assert values["savings_vs_all_purchase_cents"] == (
            ALL_PURCHASE_VALUE_CENTS - SERVE_ALL_COST_CENTS
        )


def test_purchase_only_pays_the_offer_price_for_everything(instance: InstanceRun) -> None:
    values = instance.runs["purchase_only"].values()

    assert values["units_fulfilled"] == 20
    assert values["total_cost_cents"] == ALL_PURCHASE_VALUE_CENTS
    assert values["savings_vs_all_purchase_cents"] == 0


def test_decisions_recomputation_matches_evaluator_units(instance: InstanceRun) -> None:
    for run in instance.runs.values():
        hand_units = sum(d.quantity for d in run.raw.decisions)
        hand_cost = sum(d.cost_cents or 0 for d in run.raw.decisions)
        assert run.values()["units_fulfilled"] == hand_units
        assert run.values()["total_cost_cents"] == hand_cost


def test_repeated_calls_give_identical_decisions(instance: InstanceRun) -> None:
    assert all(run.repeats_identical is True for run in instance.runs.values())
    assert all(run.decisions_sha256 for run in instance.runs.values())


def test_single_repeat_records_no_repeat_check() -> None:
    one = run_instance(small_priced_problem(), "current", CORE_SPECS, None, Timing(1, 1))

    assert all(run.repeats_identical is None for run in one.runs.values())


def test_decisions_digest_depends_on_the_decisions(instance: InstanceRun) -> None:
    fcfs = instance.runs["fcfs"].raw.decisions
    purchase_only = instance.runs["purchase_only"].raw.decisions

    assert decisions_digest(fcfs) == decisions_digest(fcfs)
    assert decisions_digest(fcfs) != decisions_digest(purchase_only)


def test_limit_hit_is_none_for_baselines_and_false_when_optimal(instance: InstanceRun) -> None:
    assert instance.runs["fcfs"].limit_hit is None
    assert instance.runs[ENGINE_DEFAULT_NAME].limit_hit is False


def test_engine_config_names_are_distinct_and_run_with_declared_settings() -> None:
    spec: MethodSpec = weighted_spec(1, 10)

    config = spec.config("current")

    assert spec.name == "weighted_c1_f10"
    assert (config.weights.fulfillment, config.weights.cost, config.weights.fairness) == (
        100,
        1,
        10,
    )


def test_baseline_spec_has_no_engine_config() -> None:
    with pytest.raises(ValueError, match="baseline"):
        CORE_SPECS[0].config("current")


def test_clean_instance_has_no_integrity_or_status_failures(instance: InstanceRun) -> None:
    cases = detect_failures(context(), instance)

    assert [c for c in cases if c.category in ("integrity", "status")] == []


def test_injected_violation_is_detected_as_an_integrity_failure(instance: InstanceRun) -> None:
    broken = with_run(instance, "fcfs", violations=("fake: lot L1 oversubscribed",))

    cases = detect_failures(context(), broken)

    found = [c for c in cases if c.rule == "violations"]
    assert len(found) == 1
    assert found[0].method == "fcfs"
    assert found[0].category == "integrity"
    assert found[0].expected is False
    assert found[0].detail["count"] == 1


def test_injected_digest_mismatch_is_detected(instance: InstanceRun) -> None:
    broken = with_run(instance, "cost_first", received_digest="0" * 64)

    cases = detect_failures(context(), broken)

    assert [c.method for c in cases if c.rule == "constraints_not_identical"] == ["cost_first"]


def test_injected_non_repeatable_decisions_are_detected(instance: InstanceRun) -> None:
    broken = with_run(instance, "fcfs", repeats_identical=False)

    cases = detect_failures(context(), broken)

    assert [c.method for c in cases if c.rule == "decisions_not_repeatable"] == ["fcfs"]


def test_injected_non_optimal_engine_status_is_a_listed_failure(instance: InstanceRun) -> None:
    broken = with_run(instance, ENGINE_FULFILLMENT_FIRST_NAME, status="FEASIBLE")

    cases = detect_failures(context(), broken)

    rules = {c.rule: c for c in cases if c.method == ENGINE_FULFILLMENT_FIRST_NAME}
    assert rules["engine_not_optimal"].expected is False
    assert rules["status_not_as_expected"].detail["status"] == "FEASIBLE"


def test_declared_status_marks_the_engine_failure_as_expected(instance: InstanceRun) -> None:
    broken = with_run(instance, ENGINE_DEFAULT_NAME, status="INFEASIBLE")
    ctx = Context("test", "point", 1, QUALITY_ENGINES, {ENGINE_DEFAULT_NAME: "INFEASIBLE"})

    cases = detect_failures(ctx, broken)

    not_optimal = [c for c in cases if c.rule == "engine_not_optimal"]
    assert [c.expected for c in not_optimal] == [True]
    assert [c for c in cases if c.rule == "status_not_as_expected"] == []


def test_baseline_status_other_than_completed_is_a_failure(instance: InstanceRun) -> None:
    broken = with_run(instance, "fcfs", status="BUDGET_NOT_EVALUABLE")

    cases = detect_failures(context(), broken)

    assert [c.method for c in cases if c.rule == "status_not_as_expected"] == ["fcfs"]


def test_quality_failure_when_a_baseline_fulfils_more_than_the_engine(
    instance: InstanceRun,
) -> None:
    metrics = instance.runs[ENGINE_DEFAULT_NAME].metrics
    assert metrics is not None
    weaker = replace(metrics, units_fulfilled=15)
    broken = with_run(instance, ENGINE_DEFAULT_NAME, metrics=weaker)

    cases = detect_failures(context(), broken)

    found = [c for c in cases if c.rule == "engine_fewer_units_than_baseline"]
    assert [c.method for c in found] == [ENGINE_DEFAULT_NAME]
    assert found[0].gap == 5
    assert found[0].category == "quality"


def test_runtime_exceedance_uses_the_declared_threshold(instance: InstanceRun) -> None:
    slow = with_run(
        instance, ENGINE_DEFAULT_NAME, runtime_seconds_median=ENGINE_RUNTIME_THRESHOLD_SECONDS + 1
    )

    found = detect_runtime_exceedances(context(), slow)

    assert [e["method"] for e in found] == [ENGINE_DEFAULT_NAME]
    assert detect_runtime_exceedances(context(), instance) == ()


def test_failure_summary_counts_by_rule_and_flags_unexpected_integrity(
    instance: InstanceRun,
) -> None:
    broken = with_run(instance, "fcfs", violations=("fake",))
    cases = detect_failures(context(), broken)

    summary = summarize_failures(cases)

    assert summary["total"] == len(cases)
    assert summary["by_rule"] == {"violations": 1}
    assert summary["unexpected_integrity"] == 1
    assert isinstance(summary["worst_per_rule"], dict)


def test_failure_case_json_round_trip_keys() -> None:
    case = FailureCase("s", "p", 3, "m", "violations", "integrity", False, 2, {"count": 2})

    assert list(case.to_json()) == [
        "scope",
        "point",
        "seed",
        "method",
        "rule",
        "category",
        "expected",
        "gap",
        "detail",
    ]


def test_verification_passes_on_a_clean_instance(instance: InstanceRun) -> None:
    record = verify_instance(instance)

    assert record["constraints_identical"] is True
    assert record["digests_identical"] is True
    assert record["methods_with_violations"] == []
    assert record["engine_decisions_pass_same_evaluator"] is True
    assert record["instance_digest"] == instance.instance_digest


def test_verification_fails_on_an_injected_violation_in_the_engine(instance: InstanceRun) -> None:
    broken = with_run(instance, ENGINE_DEFAULT_NAME, violations=("fake",))

    record = verify_instance(broken)

    assert record["constraints_identical"] is False
    assert record["engine_decisions_pass_same_evaluator"] is False
    assert record["methods_with_violations"] == [ENGINE_DEFAULT_NAME]


def test_verification_fails_on_a_digest_mismatch(instance: InstanceRun) -> None:
    broken = with_run(instance, "fcfs", received_digest="f" * 64)

    record = verify_instance(broken)

    assert record["constraints_identical"] is False
    assert record["methods_with_digest_mismatch"] == ["fcfs"]


def test_verification_summary_counts(instance: InstanceRun) -> None:
    good = verify_instance(instance)
    bad_digest = verify_instance(with_run(instance, "fcfs", received_digest="f" * 64))
    bad_violation = verify_instance(with_run(instance, "fcfs", violations=("fake",)))

    summary = summarize_verification([good, bad_digest, bad_violation], method_runs=18)

    assert summary == {
        "instances_checked": 3,
        "instances_constraints_identical": 1,
        "instances_with_digest_mismatch": 1,
        "instances_with_violations": 1,
        "method_runs_checked": 18,
    }
