"""The markdown is generated from the JSON: every number in it must already be in the JSON."""

import json
import re

import pytest
from sweeps_helpers import micro_report_text

from app.optimization.sweeps.analysis_md import render_markdown
from app.optimization.sweeps.instances import SYNTHETIC_LABEL
from app.optimization.sweeps.md_format import cell

NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])")
REQUIRED_HEADINGS = (
    "## Verdict summary (SYNTHETIC)",
    "## Sweeps (SYNTHETIC)",
    "## Stress tests (SYNTHETIC)",
    "## Failure cases",
    "## Identical-constraint verification",
    "## Runtime (wall clock, machine dependent)",
    "## Real data: historical scenarios (REAL)",
    "## What-if on real demand (WHAT-IF, not real supply)",
    "## Limitations",
    "## Weaknesses computed from the data",
)


@pytest.fixture(scope="module")
def report() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(micro_report_text())
    return loaded


@pytest.fixture(scope="module")
def markdown(report: dict[str, object]) -> str:
    return render_markdown(report)


def test_markdown_contains_every_required_section_in_order(markdown: str) -> None:
    positions = [markdown.index(h) for h in REQUIRED_HEADINGS if h in markdown]

    assert len(positions) == len(REQUIRED_HEADINGS)
    verdict, sweeps, stress, failures, verification = positions[:5]
    assert verdict < sweeps < stress < failures < verification


def test_markdown_has_no_number_that_is_absent_from_the_json(markdown: str) -> None:
    json_numbers = set(NUMBER.findall(micro_report_text()))

    invented = sorted(set(NUMBER.findall(markdown)) - json_numbers)

    assert invented == []


def test_markdown_numbers_check_detects_an_invented_number(markdown: str) -> None:
    tampered = markdown + "\nInvented: 987654321.123\n"
    json_numbers = set(NUMBER.findall(micro_report_text()))

    assert set(NUMBER.findall(tampered)) - json_numbers == {"987654321.123"}


def test_markdown_is_a_pure_function_of_the_json(report: dict[str, object]) -> None:
    assert render_markdown(report) == render_markdown(json.loads(json.dumps(report)))


def test_markdown_labels_synthetic_and_real_parts_separately(markdown: str) -> None:
    assert SYNTHETIC_LABEL.split(" (")[0] in markdown
    assert "SYNTHETIC" in markdown.split("## Real data")[0]
    real_part = markdown.split("## Real data: historical scenarios (REAL)")[1]
    real_part = real_part.split("## Weaknesses computed from the data")[0]
    assert "SYNTHETIC (generated" not in real_part
    assert "NOT real supply" in real_part


def test_markdown_states_the_small_sample_size_and_metric_direction(markdown: str) -> None:
    assert "better when higher" in markdown
    assert "better when lower" in markdown
    assert re.search(r"small", markdown, re.IGNORECASE)


def test_markdown_never_prints_nan_or_python_reprs(markdown: str) -> None:
    for bad in ("nan", "NaN", "Fraction(", "None None"):
        assert bad not in markdown, bad


def test_cell_renders_values_without_arithmetic() -> None:
    assert cell(None) == "None"
    assert cell(True) == "true"
    assert cell(0.083333) == "0.083333"
    assert cell("a|b") == "a/b"
    assert cell(12) == "12"
    assert cell("2822/9") == "2822/9"
