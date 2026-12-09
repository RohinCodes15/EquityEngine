"""Markdown: stress tests (scale, degenerate cases) and the runtime tables."""

from collections.abc import Mapping, Sequence
from typing import Any

from app.optimization.sweeps.md_format import fill, heading, paragraph, table

Report = Mapping[str, Any]
SCALE_METRICS: tuple[str, ...] = (
    "units_fulfilled",
    "min_fairness_bps",
    "number_of_shipments",
    "cost_per_fulfilled_unit_cents",
)


def scale_section(
    stress: Mapping[str, Any], methods: Sequence[str], engines: Sequence[str]
) -> list[str]:
    scale = stress["scale"]
    sizes = scale["sizes"]
    lines = heading(3, "Scale")
    lines += paragraph(scale["label"])
    rows = [
        [
            s["point"],
            s["n_instances"],
            s["facts_summary"]["n_lots"]["mean"],
            s["facts_summary"]["n_requests"]["mean"],
            s["facts_summary"]["n_entities"]["mean"],
            s["facts_summary"]["n_pairs"]["mean"],
            s["timing_repeats"],
        ]
        for s in sizes
    ]
    lines += table(
        [
            "size",
            "seeds run",
            "mean lots",
            "mean requests",
            "mean entities (used)",
            "mean pairs",
            "engine timing repeats",
        ],
        rows,
    )
    lines += heading(4, "Engine status and deterministic-time limit")
    rows = []
    for s in sizes:
        for e in engines:
            summary = s["engine_limit_summary"][e]
            rows.append(
                [
                    s["point"],
                    e,
                    summary["status_counts"],
                    summary["instances_with_limit_hit"],
                    summary["n_instances"],
                    summary["stage_deterministic_time_max"],
                ]
            )
    lines += table(
        [
            "size",
            "engine",
            "statuses",
            "instances with a stage at the limit",
            "instances",
            "largest stage deterministic time",
        ],
        rows,
    )
    for metric in SCALE_METRICS:
        rows = [[s["point"], *(s["aggregates"][m][metric]["mean"] for m in methods)] for s in sizes]
        lines += heading(4, f"Mean {metric} by size")
        lines += table(["size", *methods], rows)
    return lines


def _expectation_lines(case: Mapping[str, Any]) -> list[list[object]]:
    return [
        [case["case"], e["name"], "pass" if e["passed"] else "FAIL", e["detail"]]
        for e in case["expectations"]
    ]


def degenerate_section(stress: Mapping[str, Any]) -> list[str]:
    block = stress["degenerate"]
    cases = block["cases"]
    lines = heading(3, "Degenerate cases")
    lines += paragraph(block["label"])
    lines += paragraph(
        fill(
            "Cases: {n}. Cases where every pre-declared expectation held: {p}. Expectations were "
            "written before any run and are checked by code.",
            {"n": block["n_cases"], "p": block["n_cases_all_expectations_passed"]},
        )
    )
    rows = [
        [
            c["case"],
            "all passed" if c["all_expectations_passed"] else "FAILED",
            c["violations_total"],
            c["statuses"]["engine_default"],
            c["statuses"]["engine_fulfillment_first"],
            c["fairness_floor_for_baselines"],
            c["description"],
        ]
        for c in cases
    ]
    lines += table(
        [
            "case",
            "expectations",
            "violations",
            "engine_default status",
            "engine_fulfillment_first status",
            "floor for baselines",
            "description",
        ],
        rows,
    )
    lines += heading(4, "Every expectation and its recorded detail")
    details = [row for c in cases for row in _expectation_lines(c)]
    lines += table(["case", "expectation", "result", "detail"], details)
    return lines


def runtime_section(report: Report, methods: Sequence[str]) -> list[str]:
    lines = heading(2, "Runtime (wall clock, machine dependent)")
    lines += paragraph(
        "Medians are of the algorithm call only. Runtime values are the only non-deterministic "
        "fields of the report."
    )
    lines += heading(3, "Median seconds over all instances of each sweep")
    for name, sweep in report["synthetic_sweeps"].items():
        block = sweep["runtime_seconds_all_points"]
        lines += table(
            ["sweep", *(m for m in block)],
            [[name, *(block[m]["median"] for m in block)]],
        )
    lines += heading(3, "Scale: median seconds per size and method")
    sizes = report["synthetic_stress"]["scale"]["sizes"]
    lines += table(
        ["size", *methods],
        [[s["point"], *(s["runtime_seconds"][m]["median"] for m in methods)] for s in sizes],
    )
    lines += heading(3, "Scale: runtime growth relative to the smallest size")
    growth = report["synthetic_stress"]["scale"]["runtime_growth"]
    rows = [
        [m, entry["size"], entry["median_seconds"], entry["ratio_to_smallest"]]
        for m, series in growth.items()
        for entry in series
    ]
    lines += table(["method", "size", "median seconds", "ratio to smallest size"], rows)
    lines += heading(3, "Engine calls over the declared runtime threshold")
    lines += _runtime_exceedances(report)
    return lines


def _runtime_exceedances(report: Report) -> list[str]:
    cases = report["failure_cases"]["synthetic"]["runtime_threshold_exceeded"]
    cases += report["failure_cases"]["real_data"]["runtime_threshold_exceeded"]
    if not cases:
        return paragraph("None.")
    rows = [
        [
            c["scope"],
            c["point"],
            c["seed"],
            c["method"],
            c["runtime_seconds"],
            c["runtime_threshold_seconds"],
        ]
        for c in cases
    ]
    return table(["scope", "point", "seed", "method", "seconds", "threshold seconds"], rows)


def runtime_weakness_lines(report: Report) -> list[str]:
    return [f"- {fill(i['statement'], i['values'])}" for i in report["runtime_weaknesses"]] + [""]
