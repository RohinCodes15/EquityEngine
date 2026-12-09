"""SYNTHETIC stress tests: (a) scale and (b) degenerate cases with pre-declared expectations.

Scale records the runtime of every method, the engine status per config and whether the
deterministic-time limit was hit. Degenerate cases record pass/fail of each declared expectation,
the violation count and the statuses. Both are separate from the sweeps and from real data.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.optimization.models import Scenario
from app.optimization.sweeps.failures import (
    Context,
    FailureCase,
    detect_failures,
    detect_runtime_exceedances,
)
from app.optimization.sweeps.grids import BenchmarkPlan
from app.optimization.sweeps.instances import (
    SYNTHETIC_LABEL,
    instance_facts_extended,
    scale_point,
)
from app.optimization.sweeps.methods import CORE_SPECS, ENGINE_NAMES, engine_names
from app.optimization.sweeps.rows import instance_row
from app.optimization.sweeps.runner import Timing, run_instance
from app.optimization.sweeps.stress_cases import StressCase, degenerate_cases
from app.optimization.sweeps.sweeps import PointOutput, run_point
from app.optimization.sweeps.verification import verify_instance

SCENARIO: Scenario = "current"
FLOOR_NOT_APPLICABLE = "not_applicable: baselines have no fairness-floor concept"


@dataclass(frozen=True)
class StressOutput:
    scale: dict[str, object]
    degenerate: dict[str, object]
    failures: tuple[FailureCase, ...]
    runtime_exceedances: tuple[dict[str, object], ...]
    scale_verifications: tuple[dict[str, object], ...]
    degenerate_verifications: tuple[dict[str, object], ...]
    scale_method_runs: int
    scale_engine_runs: int
    degenerate_method_runs: int


def _engine_limit_summary(out: PointOutput) -> dict[str, object]:
    """Per engine: status counts and in how many instances any stage hit the limit."""
    summary: dict[str, object] = {}
    for name in ENGINE_NAMES:
        runs = [inst.runs[name] for inst in out.instances]
        statuses: dict[str, int] = {}
        for run in runs:
            statuses[run.status] = statuses.get(run.status, 0) + 1
        summary[name] = {
            "status_counts": dict(sorted(statuses.items())),
            "instances_with_limit_hit": sum(1 for r in runs if r.limit_hit),
            "n_instances": len(runs),
            "stage_deterministic_time_max": max(
                (s.deterministic_time for r in runs for s in r.raw.stages), default=0.0
            ),
        }
    return summary


def _runtime_growth(sections: Sequence[dict[str, object]]) -> dict[str, object]:
    """Median runtime of each method at each size divided by its median at the smallest size."""
    first = sections[0]["runtime_seconds"]
    growth: dict[str, object] = {}
    for method in first:  # type: ignore[attr-defined]
        base = first[method]["median"]  # type: ignore[index]
        growth[method] = [
            {
                "size": s["point"],
                "median_seconds": s["runtime_seconds"][method]["median"],  # type: ignore[index]
                "ratio_to_smallest": (
                    None if not base else round(s["runtime_seconds"][method]["median"] / base, 2)  # type: ignore[index]
                ),
            }
            for s in sections
        ]
    return growth


def run_scale(plan: BenchmarkPlan) -> tuple[dict[str, object], PointOutput, list[PointOutput]]:
    outputs: list[PointOutput] = []
    sections: list[dict[str, object]] = []
    for size in plan.scale_sizes:
        point = scale_point(size.key, size.overrides())
        timing = Timing(plan.repeats.baselines, plan.repeats_for_scale(size))
        out = run_point(plan, point, CORE_SPECS, timing, "stress:scale", size.seeds)
        section = {
            **out.section,
            "size": {"lots": size.lots, "requests": size.requests, "entities": size.entities},
            "engine_limit_summary": _engine_limit_summary(out),
            "timing_repeats": timing.engine_repeats,
        }
        outputs.append(out)
        sections.append(section)
    body: dict[str, object] = {
        "data_kind": "synthetic",
        "label": SYNTHETIC_LABEL,
        "sizes": sections,
        "runtime_growth": _runtime_growth(sections),
    }
    return body, outputs[0], outputs


def _case_section(
    case: StressCase, plan: BenchmarkPlan
) -> tuple[dict[str, object], list[FailureCase], list[dict[str, object]], dict[str, object], int]:
    timing = Timing(plan.repeats.degenerate, plan.repeats.degenerate)
    instance = run_instance(case.problem, SCENARIO, case.specs, None, timing)
    verification = verify_instance(instance)
    results = []
    for expectation in case.expectations:
        passed, detail = expectation.check(instance)
        results.append({"name": expectation.name, "passed": passed, "detail": detail})
    ctx = Context(
        "stress:degenerate",
        case.name,
        None,
        quality_engines=engine_names(case.specs),
        expected_status=case.expected_status,
    )
    failures = list(detect_failures(ctx, instance))
    for result in results:
        if not result["passed"]:
            failures.append(
                FailureCase(
                    ctx.scope,
                    case.name,
                    None,
                    "expectation",
                    "expectation_failed",
                    "integrity",
                    False,
                    None,
                    {"expectation": result["name"], "detail": result["detail"]},
                )
            )
    section: dict[str, object] = {
        "data_kind": "synthetic",
        "label": SYNTHETIC_LABEL,
        "case": case.name,
        "description": case.description,
        "expected_status_by_method": dict(case.expected_status),
        "fairness_floor_bps": case.floor_bps,
        "fairness_floor_for_baselines": None if case.floor_bps is None else FLOOR_NOT_APPLICABLE,
        "expectations": results,
        "all_expectations_passed": all(r["passed"] for r in results),
        "violations_total": sum(len(r.violations) for r in instance.runs.values()),
        "statuses": {n: r.status for n, r in instance.runs.items()},
        "instance": instance_row(
            None, instance_facts_extended(case.problem), instance, verification, True
        ),
    }
    slow = list(detect_runtime_exceedances(ctx, instance))
    return section, failures, slow, verification, len(instance.runs)


def run_degenerate(
    plan: BenchmarkPlan,
) -> tuple[
    dict[str, object], list[FailureCase], list[dict[str, object]], list[dict[str, object]], int
]:
    sections: list[object] = []
    failures: list[FailureCase] = []
    slow: list[dict[str, object]] = []
    verifications: list[dict[str, object]] = []
    runs = 0
    for case in degenerate_cases():
        section, found, slower, verification, n = _case_section(case, plan)
        sections.append(section)
        failures += found
        slow += slower
        verifications.append(verification)
        runs += n
    cases = [s for s in sections if isinstance(s, dict)]
    body: dict[str, object] = {
        "data_kind": "synthetic",
        "label": SYNTHETIC_LABEL,
        "n_cases": len(cases),
        "n_cases_all_expectations_passed": sum(1 for c in cases if c["all_expectations_passed"]),
        "cases": cases,
    }
    return body, failures, slow, verifications, runs


def run_stress(plan: BenchmarkPlan) -> StressOutput:
    scale, _, scale_outputs = run_scale(plan)
    degenerate, failures, slow, verifications, runs = run_degenerate(plan)
    scale_runs = len(CORE_SPECS) * sum(len(o.instances) for o in scale_outputs)
    return StressOutput(
        scale,
        degenerate,
        (*(f for o in scale_outputs for f in o.failures), *failures),
        (*(e for o in scale_outputs for e in o.exceedances), *slow),
        tuple(v for o in scale_outputs for v in o.verifications),
        tuple(verifications),
        scale_runs,
        len(ENGINE_NAMES) * sum(len(o.instances) for o in scale_outputs),
        runs,
    )
