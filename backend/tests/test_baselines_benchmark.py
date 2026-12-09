"""Benchmark harness, report builder and CLI (small synthetic inputs only)."""

import json
from pathlib import Path

import pytest
from optimization_helpers import lot, pair, problem, request

from app.optimization.baselines import benchmark, run_baselines
from app.optimization.baselines.benchmark import (
    ENGINE_CONFIGS,
    RealScenarioInput,
    build_report,
    real_arrival_order,
    run_all,
    strip_runtime,
)
from app.optimization.baselines.outcome import ALGORITHM_NAMES, BaselineOutcome
from app.optimization.baselines.synthetic import REGIMES
from app.optimization.models import Problem
from app.optimization.results import Decision

RUN_NAMES = (*ALGORITHM_NAMES, *ENGINE_CONFIGS)


def real_like() -> Problem:
    """One lot against three requests, no prices, no offers, no budgets (like the real data)."""
    return problem(
        lots=[lot("L1", 20)],
        requests=[request("rA", "A", 12), request("rB", "B", 9), request("rC", "C", 7)],
        pairs=[pair("L1", "rA"), pair("L1", "rB"), pair("L1", "rC")],
    )


def real_input() -> RealScenarioInput:
    return RealScenarioInput("current", real_like(), ("rB", "rA", "rC"))


def small_report() -> dict[str, object]:
    return build_report(seeds=(1, 2), regimes=REGIMES[:2], repeats=1, real_inputs=(real_input(),))


def test_engine_configs_are_the_two_declared_ones() -> None:
    assert ENGINE_CONFIGS == {
        "engine_default": ("fairness", "fulfillment", "cost"),
        "engine_fulfillment_first": ("fulfillment", "cost", "fairness"),
    }


def test_run_all_returns_every_algorithm_and_both_engine_configs() -> None:
    runs = run_all(real_like(), "current", ("rB", "rA", "rC"), repeats=1)

    assert tuple(runs) == RUN_NAMES
    assert all(r.evaluation.violations == () for r in runs.values())
    assert runs["fcfs"].evaluation.metrics is not None
    assert runs["fcfs"].evaluation.metrics.units_fulfilled == 20
    assert runs["purchase_only"].evaluation.metrics is not None
    assert runs["purchase_only"].evaluation.metrics.units_fulfilled == 0
    assert runs["engine_default"].status == "OPTIMAL"
    assert all(r.runtime_seconds_median >= 0 for r in runs.values())


def test_an_infeasible_algorithm_aborts_the_run_instead_of_being_scored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def over_ship(name: str, prob: Problem, scenario: str, order: object) -> BaselineOutcome:
        bad = Decision(
            kind="transfer",
            lot_id="L1",
            request_id="rA",
            entity_id="A",
            device_type="ap",
            quantity=99,
            tier="candidate_current",
        )
        return BaselineOutcome(algorithm=name, status="COMPLETED", decisions=(bad,))

    monkeypatch.setattr(benchmark, "run_baseline", over_ship)

    with pytest.raises(benchmark.BenchmarkIntegrityError, match="exceeds"):
        run_all(real_like(), "current", None, repeats=1)


def test_real_arrival_order_is_request_date_then_request_id(tmp_path: Path) -> None:
    csv_path = tmp_path / "demand.csv"
    csv_path.write_text(
        "request_id,request_date,quantity\n"
        "rA,2026-11-02,12\nrB,2026-11-01,9\nrC,2026-11-02,7\nrZ,2020-01-01,1\n",
        encoding="utf-8",
    )

    order = real_arrival_order(real_like(), csv_path)

    assert order == ("rB", "rA", "rC")  # rZ is not in the problem; rA < rC on the date tie


def test_real_arrival_order_rejects_a_missing_or_blank_date(tmp_path: Path) -> None:
    csv_path = tmp_path / "demand.csv"
    csv_path.write_text("request_id,request_date\nrA,2026-11-02\nrB,\n", encoding="utf-8")

    with pytest.raises(ValueError, match="request_date"):
        real_arrival_order(real_like(), csv_path)


def test_report_layout_and_declared_content() -> None:
    report = small_report()

    assert list(report) == ["meta", "real_data", "synthetic", "limitations"]
    meta = report["meta"]
    assert isinstance(meta, dict)
    assert meta["generated_for_asof"] == "2026-12-09"
    assert "generated" in str(meta["synthetic_statement"]).lower()
    assert "not real" in str(meta["synthetic_statement"]).lower()
    assert "unknown" in str(meta["real_data_statement"]).lower()
    assert list(meta["engine_configs"]) == list(ENGINE_CONFIGS)  # type: ignore[call-overload]
    assert meta["seeds"] == [1, 2]
    assert set(meta["algorithms"]) == set(ALGORITHM_NAMES)  # type: ignore[call-overload]
    assert isinstance(report["limitations"], list) and report["limitations"]


def test_real_data_section_has_every_run_with_empty_violations() -> None:
    report = small_report()
    runs = report["real_data"]["current"]["runs"]  # type: ignore[index]

    assert tuple(runs) == RUN_NAMES
    for run in runs.values():
        assert run["violations"] == []
        assert "runtime_seconds_median" in run
    fcfs = runs["fcfs"]["metrics"]
    assert fcfs["units_fulfilled"] == 20
    assert fcfs["transfer_cost_cents"] is None and fcfs["transfer_cost_complete"] is False
    assert fcfs["cost_per_fulfilled_unit_cents"] is None
    assert runs["purchase_only"]["metrics"]["units_fulfilled"] == 0


def test_synthetic_section_reports_aggregates_wtl_and_per_instance_table() -> None:
    report = small_report()
    synthetic = report["synthetic"]["regimes"]  # type: ignore[index]

    assert list(synthetic) == ["scarce_supply", "balanced"]
    regime = synthetic["scarce_supply"]
    assert regime["n_instances"] == 2
    assert set(regime["engine_status_counts"]) == set(ENGINE_CONFIGS)
    assert set(regime["aggregates"]) == set(RUN_NAMES)
    assert "units_fulfilled" in regime["aggregates"]["fcfs"]
    assert "runtime_seconds_median" in regime["aggregates"]["fcfs"]
    for engine_name in ENGINE_CONFIGS:
        assert set(regime["win_tie_loss"][engine_name]) == set(ALGORITHM_NAMES)
    assert [row["seed"] for row in regime["per_instance"]] == [1, 2]
    assert set(regime["per_instance"][0]["runs"]) == set(RUN_NAMES)
    assert all(
        {"win", "tie", "loss", "not_comparable"}
        == set(case) & {"win", "tie", "loss", "not_comparable"}
        for case in regime["baseline_beats_engine"]
    )


def test_baseline_beats_engine_list_matches_the_counts() -> None:
    regime = small_report()["synthetic"]["regimes"]["balanced"]  # type: ignore[index]

    expected = sum(
        1
        for engine_name in ENGINE_CONFIGS
        for baseline in ALGORITHM_NAMES
        for counts in regime["win_tie_loss"][engine_name][baseline].values()
        if counts["loss"] > 0
    )

    assert len(regime["baseline_beats_engine"]) == expected


def test_report_is_deterministic_apart_from_runtime_keys() -> None:
    first = strip_runtime(small_report())
    second = strip_runtime(small_report())

    assert json.dumps(first, indent=2) == json.dumps(second, indent=2)


def test_report_is_strict_json_with_runtime_the_only_float_source_besides_jain() -> None:
    text = json.dumps(small_report(), indent=2, allow_nan=False)

    assert json.loads(text)["meta"]["generated_for_asof"] == "2026-12-09"


def test_strip_runtime_removes_every_runtime_key_at_any_depth() -> None:
    data = {"a": {"runtime_seconds_median": 1.0, "b": [{"runtime_seconds_median": 2, "c": 3}]}}

    assert strip_runtime(data) == {"a": {"b": [{"c": 3}]}}


def test_cli_refuses_any_other_output_path_before_computing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def explode(*args: object, **kwargs: object) -> object:
        raise AssertionError("must not compute for a refused path")

    monkeypatch.setattr(run_baselines, "build_report", explode)
    monkeypatch.setattr(run_baselines, "load_real_inputs", explode)
    target = tmp_path / "other.json"

    for bad in (str(target), "reports/other.json", "data/optimization/current.json", "../x.json"):
        assert run_baselines.main(["--out", bad]) == 2
    assert not target.exists()


def test_resolve_out_path_accepts_only_the_report_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(run_baselines, "ROOT", tmp_path)
    monkeypatch.setattr(
        run_baselines, "REPORT_PATH", tmp_path / "reports" / "baseline_results.json"
    )

    assert run_baselines.resolve_out_path(None) == tmp_path / "reports" / "baseline_results.json"
    assert (
        run_baselines.resolve_out_path("reports/baseline_results.json")
        == tmp_path / "reports" / "baseline_results.json"
    )
    with pytest.raises(ValueError, match="baseline_results.json"):
        run_baselines.resolve_out_path("reports/baseline_results.json.bak")


def test_cli_writes_only_the_report_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out = tmp_path / "reports" / "baseline_results.json"
    monkeypatch.setattr(run_baselines, "ROOT", tmp_path)
    monkeypatch.setattr(run_baselines, "REPORT_PATH", out)
    monkeypatch.setattr(run_baselines, "load_real_inputs", lambda: (real_input(),))
    monkeypatch.setattr(
        run_baselines,
        "build_report",
        lambda real_inputs: build_report(
            seeds=(1,), regimes=REGIMES[:1], repeats=1, real_inputs=real_inputs
        ),
    )

    assert run_baselines.main([]) == 0

    written = json.loads(out.read_text(encoding="utf-8"))
    assert list(written) == ["meta", "real_data", "synthetic", "limitations"]
    assert [p.name for p in tmp_path.rglob("*") if p.is_file()] == ["baseline_results.json"]
