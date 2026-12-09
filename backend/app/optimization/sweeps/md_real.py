"""Markdown: the real-data sections (historical and what-if) and the failure-case section."""

from collections.abc import Mapping, Sequence
from typing import Any

from app.optimization.sweeps.md_format import fill, heading, paragraph, table

Report = Mapping[str, Any]
REAL_COLUMNS: tuple[str, ...] = (
    "units_fulfilled",
    "fulfillment_bps",
    "min_fairness_bps",
    "min_group_pct_of_demand",
    "jain_index",
    "groups_with_zero_fulfillment",
    "number_of_shipments",
)
WHATIF_TABLES: tuple[str, ...] = (
    "units_fulfilled",
    "min_fairness_bps",
    "jain_index",
    "groups_with_zero_fulfillment",
)


def historical_section(report: Report) -> list[str]:
    block = report["real_data_historical"]
    lines = heading(2, "Real data: historical scenarios (REAL)")
    lines += paragraph(block["label"])
    for sc in block["scenarios"]:
        facts = sc["facts"]
        lines += heading(3, sc["scenario_label"])
        lines += paragraph(
            fill(
                "Lots {l}, requests {r}, fairness groups {g}, eligible pairs {p}, offers {o}, "
                "demand {d} units, lot supply {s} units. Budget set: {b}.",
                {
                    "l": facts["n_lots"],
                    "r": facts["n_requests"],
                    "g": facts["n_groups"],
                    "p": facts["n_pairs"],
                    "o": facts["n_offers"],
                    "d": facts["total_demand_units"],
                    "s": facts["total_lot_units"],
                    "b": facts["has_budget"],
                },
            )
        )
        lines += paragraph(f"Cost and savings: {sc['cost_reason']}.")
        rows = [
            [
                name,
                run["status"],
                *(run["metrics"][c] for c in REAL_COLUMNS),
                run["cost_and_savings"]["total_cost_cents"],
                run["cost_and_savings"]["savings_vs_all_purchase_cents"],
                run.get("limit_hit"),
                run["violation_count"],
            ]
            for name, run in sc["runs"].items()
        ]
        lines += table(
            ["method", "status", *REAL_COLUMNS, "total cost", "savings", "limit hit", "violations"],
            rows,
        )
        lines += heading(4, "Weighted-mode notes")
        lines += table(
            ["config", "exchange-rate warning"],
            [[n, w["exchange_rate_warning"]] for n, w in sc["weighted_mode_notes"].items()],
        )
    return lines


def whatif_section(report: Report, methods: Sequence[str]) -> list[str]:
    block = report["real_data_whatif"]
    lines = heading(2, "What-if on real demand (WHAT-IF, not real supply)")
    lines += paragraph(block["label"])
    for sc in block["scenarios"]:
        lines += heading(3, f"{sc['scenario_label']}")
        lines += paragraph(sc["note"])
        for metric in WHATIF_TABLES:
            rows = [
                [
                    p["point"],
                    p["lot_units"],
                    p["supply_bps_of_candidate_demand"],
                    *(p["runs"][m]["metrics"][metric] for m in methods),
                ]
                for p in sc["points"]
            ]
            lines += heading(4, f"{metric}")
            lines += table(["point", "lot units", "supply bps of candidate demand", *methods], rows)
        statuses = [[p["point"], *(p["runs"][m]["status"] for m in methods)] for p in sc["points"]]
        lines += heading(4, "Statuses")
        lines += table(["point", *methods], statuses)
    return lines


def failure_section(report: Report) -> list[str]:
    lines = heading(2, "Failure cases")
    for kind, label in (("synthetic", "SYNTHETIC"), ("real_data", "REAL DATA and what-if")):
        block = report["failure_cases"][kind]
        summary = block["summary"]
        lines += heading(3, label)
        lines += paragraph(
            fill(
                "Total listed: {t}. Expected by declaration: {e}. Unexpected integrity cases: "
                "{i}. Method runs with an unexpected status: {u}. Engine calls over the runtime "
                "threshold: {r}.",
                {
                    "t": summary["total"],
                    "e": summary["expected_by_declaration"],
                    "i": summary["unexpected_integrity"],
                    "u": summary["unexpected_status_method_runs"],
                    "r": block["runtime_threshold_exceeded_count"],
                },
            )
        )
        lines += table(["rule", "count"], [[k, v] for k, v in summary["by_rule"].items()])
        lines += table(["scope", "count"], [[k, v] for k, v in summary["by_scope"].items()])
        for rule, worst in summary["worst_per_rule"].items():
            lines += heading(4, f"Worst cases: {rule}")
            lines += table(
                ["scope", "point", "seed", "method", "expected", "gap", "detail"],
                [
                    [
                        w["scope"],
                        w["point"],
                        w["seed"],
                        w["method"],
                        w["expected"],
                        w["gap"],
                        w["detail"],
                    ]
                    for w in worst
                ],
            )
    return lines
