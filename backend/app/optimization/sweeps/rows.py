"""JSON rows for one method run and one instance. Exact values: ints, "p/q" strings, floats."""

from collections.abc import Mapping

from app.optimization.baselines.metrics import exact_json
from app.optimization.sweeps.runner import InstanceRun, MethodRun


def metric_values_json(run: MethodRun) -> dict[str, object]:
    return {name: exact_json(value) for name, value in run.values().items()}


def method_row(run: MethodRun, with_decisions_digest: bool = False) -> dict[str, object]:
    row: dict[str, object] = {
        "status": run.status,
        "budget_check": run.budget_check,
        "received_digest": run.received_digest,
        "violation_count": len(run.violations),
        "repeats_identical": run.repeats_identical,
    }
    if with_decisions_digest:
        row["decisions_sha256"] = run.decisions_sha256
    if run.kind == "engine":
        row["limit_hit"] = run.limit_hit
        row["stage_statuses"] = ",".join(s.status for s in run.raw.stages)
        row["unmet_causes"] = dict(run.raw.unmet_causes)
    row["metrics"] = metric_values_json(run)
    reasons: dict[str, str] = {}
    if run.costs is not None:
        if run.costs.total_cost_reason is not None:
            reasons["total_cost_cents"] = run.costs.total_cost_reason
        if run.costs.savings_reason is not None:
            reasons["savings_vs_all_purchase_cents"] = run.costs.savings_reason
    if reasons:
        row["none_reasons"] = reasons
    row["runtime_seconds_median"] = run.runtime_seconds_median
    return row


def instance_row(
    seed: int | None,
    facts: Mapping[str, object],
    instance: InstanceRun,
    verification: Mapping[str, object],
    with_decisions_digest: bool = False,
) -> dict[str, object]:
    return {
        "seed": seed,
        "instance_digest": instance.instance_digest,
        "facts": dict(facts),
        "constraints_identical": verification["constraints_identical"],
        "runs": {
            name: method_row(run, with_decisions_digest) for name, run in instance.runs.items()
        },
    }
