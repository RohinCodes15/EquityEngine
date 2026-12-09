"""Generate reports/benchmark_analysis.md from the JSON report. Pure formatting: every number in
the output is copied from the JSON; nothing is computed here."""

from collections.abc import Mapping, Sequence
from typing import Any

from app.optimization.sweeps.md_declarations import (
    declarations,
    title_and_kinds,
    verdict_section,
    verification,
)
from app.optimization.sweeps.md_format import bullets, fill, heading, paragraph
from app.optimization.sweeps.md_real import failure_section, historical_section, whatif_section
from app.optimization.sweeps.md_stress import (
    degenerate_section,
    runtime_section,
    runtime_weakness_lines,
    scale_section,
)
from app.optimization.sweeps.md_sweeps import fairness_sweep, grid_sweep

Report = Mapping[str, Any]
GRID_SWEEPS: tuple[str, ...] = ("budget", "supply", "transport")


def _core_names(report: Report) -> tuple[list[str], list[str], list[str]]:
    methods = list(report["meta"]["methods"]["core"])
    engines = [m for m, d in report["meta"]["methods"]["core"].items() if d["kind"] == "engine"]
    baselines = [m for m in methods if m not in engines]
    return methods, engines, baselines


def _weakness_section(report: Report) -> list[str]:
    lines = heading(2, "Weaknesses computed from the data")
    lines += paragraph(
        "Each statement below is fixed prose; its numbers come from the JSON. They are listed "
        "whether or not they flatter the engine."
    )
    lines += bullets([fill(w["statement"], w["values"]) for w in report["weaknesses"]])
    lines += heading(3, "Runtime-derived weaknesses")
    lines += runtime_weakness_lines(report)
    return lines


def _sweeps_section(report: Report, engines: Sequence[str], baselines: Sequence[str]) -> list[str]:
    sweeps = report["synthetic_sweeps"]
    lines = heading(2, "Sweeps (SYNTHETIC)")
    for name in GRID_SWEEPS:
        lines += grid_sweep(sweeps[name], engines, baselines)
    lines += fairness_sweep(sweeps["fairness_weights"], baselines)
    return lines


def _stress_section(report: Report, methods: Sequence[str], engines: Sequence[str]) -> list[str]:
    lines = heading(2, "Stress tests (SYNTHETIC)")
    lines += scale_section(report["synthetic_stress"], methods, engines)
    lines += degenerate_section(report["synthetic_stress"])
    return lines


def render_markdown(report: Report) -> str:
    methods, engines, baselines = _core_names(report)
    lines: list[str] = []
    lines += title_and_kinds(report)
    lines += verdict_section(report)
    lines += _sweeps_section(report, engines, baselines)
    lines += _stress_section(report, methods, engines)
    lines += failure_section(report)
    lines += verification(report)
    lines += runtime_section(report, methods)
    lines += historical_section(report)
    lines += whatif_section(report, methods)
    lines += _weakness_section(report)
    lines += heading(2, "Limitations")
    lines += bullets(report["limitations"])
    lines += declarations(report)
    return "\n".join(lines).rstrip() + "\n"
