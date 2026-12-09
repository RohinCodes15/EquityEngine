"""The CLI writes only reports/benchmark_results.json and reports/benchmark_analysis.md."""

import hashlib
import json
from pathlib import Path

import pytest
from sweeps_helpers import MICRO_PLAN, real_stand_in

from app.optimization.baselines.benchmark import RealScenarioInput
from app.optimization.loader import ROOT
from app.optimization.sweeps import run_benchmark
from app.optimization.sweeps.results import strip_runtime

BASELINE_REPORT = ROOT / "docs" / "reports" / "baseline_results.json"
BASELINE_REPORT_MD5 = "24b4715636856d250a60dba3ad48bd6d"


def stand_in_inputs() -> list[RealScenarioInput]:
    return [real_stand_in()]


def refuse_to_compute() -> list[RealScenarioInput]:
    raise AssertionError("the output path must be refused before anything is computed")


@pytest.fixture
def out_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    json_path = tmp_path / "reports" / "benchmark_results.json"
    md_path = tmp_path / "reports" / "benchmark_analysis.md"
    monkeypatch.setattr(run_benchmark, "JSON_PATH", json_path)
    monkeypatch.setattr(run_benchmark, "MD_PATH", md_path)
    return json_path, md_path


def test_real_output_paths_are_the_two_reports_files() -> None:
    assert run_benchmark.JSON_PATH == ROOT / "docs" / "reports" / "benchmark_results.json"
    assert run_benchmark.MD_PATH == ROOT / "docs" / "reports" / "benchmark_analysis.md"


def test_cli_writes_both_files_and_nothing_else(
    out_paths: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    json_path, md_path = out_paths

    code = run_benchmark.main([], plan=MICRO_PLAN, load_inputs=stand_in_inputs)

    assert code == 0
    assert sorted(p.name for p in json_path.parent.iterdir()) == [
        "benchmark_analysis.md",
        "benchmark_results.json",
    ]
    report = json.loads(json_path.read_text(encoding="utf-8"))
    assert next(iter(report)) == "meta"
    assert md_path.read_text(encoding="utf-8").startswith("# EquityEngine")
    assert "wrote" in capsys.readouterr().out


def test_cli_json_is_indent_two_and_ends_with_a_newline(out_paths: tuple[Path, Path]) -> None:
    json_path, _ = out_paths

    run_benchmark.main([], plan=MICRO_PLAN, load_inputs=stand_in_inputs)

    text = json_path.read_text(encoding="utf-8")
    assert text.endswith("}\n")
    assert text == json.dumps(json.loads(text), indent=2) + "\n"


def test_two_cli_runs_differ_only_in_runtime_keys(
    out_paths: tuple[Path, Path], tmp_path: Path
) -> None:
    json_path, _ = out_paths

    run_benchmark.main([], plan=MICRO_PLAN, load_inputs=stand_in_inputs)
    first = json.loads(json_path.read_text(encoding="utf-8"))
    run_benchmark.main([], plan=MICRO_PLAN, load_inputs=stand_in_inputs)
    second = json.loads(json_path.read_text(encoding="utf-8"))

    assert strip_runtime(first) == strip_runtime(second)


@pytest.mark.parametrize(
    "argv",
    [
        ["--out-json", "other.json"],
        ["--out-md", "other.md"],
        ["--out-json", "reports/baseline_results.json"],
        ["--out-json", "reports/benchmark_analysis.md"],
        ["--out-md", "reports/benchmark_results.json"],
        ["--out-json", "../escape.json"],
        ["--out-json", "/tmp/benchmark_results.json"],
    ],
)
def test_cli_refuses_any_other_path_before_computing(
    argv: list[str], out_paths: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    json_path, md_path = out_paths

    code = run_benchmark.main(argv, plan=MICRO_PLAN, load_inputs=refuse_to_compute)

    assert code == 2
    assert "output path must be exactly" in capsys.readouterr().err
    assert not json_path.exists() and not md_path.exists()
    assert not (ROOT / "other.json").exists() and not (ROOT / "other.md").exists()


def test_cli_accepts_an_equivalent_spelling_of_the_allowed_path(
    out_paths: tuple[Path, Path],
) -> None:
    json_path, _ = out_paths
    spelled = str(json_path.parent / ".." / "reports" / json_path.name)

    code = run_benchmark.main(["--out-json", spelled], plan=MICRO_PLAN, load_inputs=stand_in_inputs)

    assert code == 0 and json_path.exists()


def test_resolve_out_path_rejects_a_sibling_file(tmp_path: Path) -> None:
    allowed = tmp_path / "benchmark_results.json"

    assert run_benchmark.resolve_out_path(None, allowed) == allowed.resolve()
    with pytest.raises(ValueError, match="must be exactly"):
        run_benchmark.resolve_out_path(str(tmp_path / "other.json"), allowed)


@pytest.mark.skipif(not BASELINE_REPORT.is_file(), reason="baseline report not present")
def test_existing_baseline_report_is_untouched() -> None:
    digest = hashlib.md5(BASELINE_REPORT.read_bytes(), usedforsecurity=False).hexdigest()

    assert digest == BASELINE_REPORT_MD5
