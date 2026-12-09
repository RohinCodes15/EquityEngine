"""Identical-constraint verification.

constraints_identical is true for an instance only if (1) every method's received digest equals
the instance digest, (2) every method's allocation passes the shared evaluator with zero
violations, and (3) that includes the engine configurations (their decisions go through the same
evaluator as the baselines').
"""

from collections.abc import Sequence

from app.optimization.sweeps.runner import InstanceRun


def verify_instance(instance: InstanceRun) -> dict[str, object]:
    digests = {name: run.received_digest for name, run in instance.runs.items()}
    mismatched = sorted(n for n, d in digests.items() if d != instance.instance_digest)
    with_violations = sorted(n for n, r in instance.runs.items() if r.violations)
    engine_violations = sorted(
        n for n, r in instance.runs.items() if r.kind == "engine" and r.violations
    )
    return {
        "instance_digest": instance.instance_digest,
        "digests_identical": not mismatched,
        "methods_with_digest_mismatch": mismatched,
        "methods_with_violations": with_violations,
        "engine_decisions_pass_same_evaluator": not engine_violations,
        "constraints_identical": not mismatched and not with_violations,
    }


def summarize_verification(
    records: Sequence[dict[str, object]], method_runs: int
) -> dict[str, int]:
    """Counts over instances: checked, identical, with a digest mismatch, with violations."""
    return {
        "instances_checked": len(records),
        "instances_constraints_identical": sum(1 for r in records if r["constraints_identical"]),
        "instances_with_digest_mismatch": sum(1 for r in records if not r["digests_identical"]),
        "instances_with_violations": sum(1 for r in records if r["methods_with_violations"]),
        "method_runs_checked": method_runs,
    }
