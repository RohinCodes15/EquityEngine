"""Assemble the whole report from a plan, serialize it, and strip the runtime keys.

Top-level sections, never mixed: meta, constraint_verification, verdict_summary (synthetic),
synthetic_sweeps, synthetic_stress, failure_cases (separate synthetic and real lists),
real_data_historical, real_data_whatif, weaknesses, runtime_weaknesses, limitations.
"""

import json
from collections.abc import Sequence

from app.optimization.baselines.benchmark import RealScenarioInput
from app.optimization.sweeps.failures import FailureCase, summarize_failures
from app.optimization.sweeps.grids import BenchmarkPlan
from app.optimization.sweeps.instances import SYNTHETIC_LABEL
from app.optimization.sweeps.meta import LIMITATIONS, build_meta
from app.optimization.sweeps.real_data import (
    REAL_LABEL,
    WHATIF_LABEL,
    RealOutput,
    run_historical,
    run_whatif,
)
from app.optimization.sweeps.stress import StressOutput, run_stress
from app.optimization.sweeps.sweeps import SweepOutput, run_all_sweeps
from app.optimization.sweeps.verdict import verdict_summary
from app.optimization.sweeps.verification import summarize_verification
from app.optimization.sweeps.weaknesses import build_runtime_weaknesses, build_weaknesses

RUNTIME_PREFIX = "runtime"
VERDICT_SWEEPS: tuple[str, ...] = ("budget", "supply", "transport")


def is_runtime_key(key: object) -> bool:
    return isinstance(key, str) and key.startswith(RUNTIME_PREFIX)


def strip_runtime(value: object) -> object:
    """Copy of the report without any runtime-prefixed key (the only non-deterministic fields)."""
    if isinstance(value, dict):
        return {k: strip_runtime(v) for k, v in value.items() if not is_runtime_key(k)}
    if isinstance(value, list):
        return [strip_runtime(v) for v in value]
    return value


def serialize(report: dict[str, object]) -> str:
    """Deterministic key order (insertion order), indent 2, no NaN."""
    return json.dumps(report, indent=2, allow_nan=False) + "\n"


def _failure_block(
    cases: Sequence[FailureCase], slow: Sequence[dict[str, object]]
) -> dict[str, object]:
    return {
        "summary": summarize_failures(cases),
        "cases": [c.to_json() for c in cases],
        "runtime_threshold_exceeded": list(slow),
        "runtime_threshold_exceeded_count": len(slow),
    }


def _verification_block(
    sections: dict[str, tuple[Sequence[dict[str, object]], int]],
) -> dict[str, object]:
    by_section = {
        name: summarize_verification(list(records), runs)
        for name, (records, runs) in sections.items()
    }
    total = {
        key: sum(s[key] for s in by_section.values()) for key in next(iter(by_section.values()))
    }
    return {
        "overall": total,
        "all_constraints_identical": (
            total["instances_checked"] == total["instances_constraints_identical"]
        ),
        "by_section": by_section,
    }


def _historical_block(outputs: Sequence[RealOutput]) -> dict[str, object]:
    return {
        "data_kind": "real",
        "label": REAL_LABEL,
        "scenarios": [o.section for o in outputs],
    }


def _whatif_block(outputs: Sequence[RealOutput]) -> dict[str, object]:
    return {
        "data_kind": "what_if_derived_from_real_demand",
        "label": WHATIF_LABEL,
        "scenarios": [o.section for o in outputs],
    }


def _status_counts(sweeps: dict[str, SweepOutput], stress: StressOutput) -> dict[str, int]:
    engine_runs = sum(s.engine_runs for s in sweeps.values()) + stress.scale_engine_runs
    cases = [c for s in sweeps.values() for c in s.failures if c.rule == "engine_not_optimal"] + [
        c for c in stress.failures if c.rule == "engine_not_optimal" and c.scope == "stress:scale"
    ]
    return {"engine_runs": engine_runs, "engine_not_optimal": len(cases)}


def build_report(
    plan: BenchmarkPlan, real_inputs: Sequence[RealScenarioInput]
) -> dict[str, object]:
    """The whole report as a dict with a fixed key order; a function of the plan only."""
    sweeps = run_all_sweeps(plan)
    stress = run_stress(plan)
    historical = [run_historical(plan, item) for item in real_inputs]
    whatif = [run_whatif(plan, item) for item in real_inputs]
    verdict = verdict_summary([sweeps[n] for n in VERDICT_SWEEPS], plan.bootstrap_resamples)
    synthetic_cases = [
        *(c for s in sweeps.values() for c in s.failures),
        *stress.failures,
    ]
    synthetic_slow = [
        *(e for s in sweeps.values() for e in s.runtime_exceedances),
        *stress.runtime_exceedances,
    ]
    real_cases = [c for o in (*historical, *whatif) for c in o.failures]
    real_slow = [e for o in (*historical, *whatif) for e in o.runtime_exceedances]
    verification = _verification_block(
        {
            **{
                f"synthetic_sweep_{name}": (s.verifications, s.method_runs)
                for name, s in sweeps.items()
            },
            "synthetic_stress_scale": (stress.scale_verifications, stress.scale_method_runs),
            "synthetic_stress_degenerate": (
                stress.degenerate_verifications,
                stress.degenerate_method_runs,
            ),
            "real_data_historical": (
                [v for o in historical for v in o.verifications],
                sum(o.method_runs for o in historical),
            ),
            "real_data_whatif": (
                [v for o in whatif for v in o.verifications],
                sum(o.method_runs for o in whatif),
            ),
        }
    )
    fairness = sweeps["fairness_weights"].sections["points"][0]  # type: ignore[index]
    return {
        "meta": build_meta(plan),
        "constraint_verification": verification,
        "verdict_summary": verdict,
        "synthetic_sweeps": {name: s.sections for name, s in sweeps.items()},
        "synthetic_stress": {
            "data_kind": "synthetic",
            "label": SYNTHETIC_LABEL,
            "scale": stress.scale,
            "degenerate": stress.degenerate,
        },
        "failure_cases": {
            "synthetic": _failure_block(synthetic_cases, synthetic_slow),
            "real_data": _failure_block(real_cases, real_slow),
        },
        "real_data_historical": _historical_block(historical),
        "real_data_whatif": _whatif_block(whatif),
        "weaknesses": build_weaknesses(verdict, fairness, _status_counts(sweeps, stress)),
        "runtime_weaknesses": build_runtime_weaknesses(stress.scale["runtime_growth"]),  # type: ignore[arg-type]
        "limitations": list(LIMITATIONS),
    }
