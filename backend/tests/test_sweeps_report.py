"""The whole report on a micro plan: structure, determinism, separation of real and synthetic."""

import json
from collections.abc import Iterator

import pytest
from sweeps_helpers import MICRO_PLAN, micro_report_text, real_stand_in

from app.optimization.sweeps.grids import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    MAX_DETERMINISTIC_TIME,
)
from app.optimization.sweeps.instances import SYNTHETIC_LABEL
from app.optimization.sweeps.methods import BASELINE_NAMES
from app.optimization.sweeps.real_data import REAL_LABEL, WHATIF_LABEL
from app.optimization.sweeps.results import (
    build_report,
    is_runtime_key,
    serialize,
    strip_runtime,
)

TOP_LEVEL_KEYS = [
    "meta",
    "constraint_verification",
    "verdict_summary",
    "synthetic_sweeps",
    "synthetic_stress",
    "failure_cases",
    "real_data_historical",
    "real_data_whatif",
    "weaknesses",
    "runtime_weaknesses",
    "limitations",
]
SWEEP_NAMES = ["budget", "supply", "transport", "fairness_weights"]
SYNTHETIC_SECTIONS = ("synthetic_sweeps", "synthetic_stress", "verdict_summary")
REAL_SECTIONS = ("real_data_historical", "real_data_whatif")


@pytest.fixture(scope="module")
def report() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(micro_report_text())
    return loaded


def walk_keys(node: object) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from walk_keys(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk_keys(value)


def walk_dicts(node: object) -> Iterator[dict[str, object]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk_dicts(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk_dicts(value)


def test_top_level_sections_in_fixed_order(report: dict[str, object]) -> None:
    assert list(report) == TOP_LEVEL_KEYS


def test_json_is_indent_two_with_trailing_newline() -> None:
    text = micro_report_text()

    assert text.endswith("}\n")
    assert text.splitlines()[1].startswith('  "meta"')
    assert "NaN" not in text and "Infinity" not in text


def test_sweeps_are_present_in_declared_order(report: dict[str, object]) -> None:
    sweeps = report["synthetic_sweeps"]
    assert isinstance(sweeps, dict)

    assert list(sweeps) == SWEEP_NAMES


def test_meta_records_the_declared_constants_and_the_plan(report: dict[str, object]) -> None:
    meta = report["meta"]
    assert isinstance(meta, dict)
    text = json.dumps(meta)

    assert str(BOOTSTRAP_SEED) in text
    assert str(BOOTSTRAP_RESAMPLES) in text or str(MICRO_PLAN.bootstrap_resamples) in text
    assert str(int(MAX_DETERMINISTIC_TIME)) in text
    assert meta["grids"]["budget_grid_bps"] == list(MICRO_PLAN.budget_grid_bps)
    assert meta["grids"]["sweep_seeds"] == list(MICRO_PLAN.sweep_seeds)


def test_reductions_from_the_specification_are_listed_in_meta(report: dict[str, object]) -> None:
    meta = report["meta"]
    assert isinstance(meta, dict)
    reductions = meta["reductions_from_specification"]
    assert isinstance(reductions, list)

    assert any("seeds per grid point instead of 10" in r for r in reductions)


def test_constraint_verification_counts_are_consistent(report: dict[str, object]) -> None:
    block = report["constraint_verification"]
    assert isinstance(block, dict)
    overall = block["overall"]

    assert overall["instances_checked"] > 0
    assert overall["instances_checked"] == overall["instances_constraints_identical"]
    assert overall["instances_with_digest_mismatch"] == 0
    assert overall["instances_with_violations"] == 0
    assert block["all_constraints_identical"] is True
    sections = block["by_section"]
    assert sum(s["instances_checked"] for s in sections.values()) == overall["instances_checked"]
    assert (
        sum(s["method_runs_checked"] for s in sections.values()) == overall["method_runs_checked"]
    )


def test_no_unexpected_integrity_failure_in_the_micro_run(report: dict[str, object]) -> None:
    failures = report["failure_cases"]
    assert isinstance(failures, dict)

    for part in ("synthetic", "real_data"):
        assert failures[part]["summary"]["unexpected_integrity"] == 0


def test_runtime_keys_are_the_only_difference_between_two_builds(
    report: dict[str, object],
) -> None:
    again = json.loads(serialize(build_report(MICRO_PLAN, [real_stand_in()])))

    assert strip_runtime(report) == strip_runtime(again)


def test_strip_runtime_removes_every_runtime_key(report: dict[str, object]) -> None:
    stripped = strip_runtime(report)
    assert isinstance(stripped, dict)

    assert any(is_runtime_key(k) for k in walk_keys(report))
    assert not any(is_runtime_key(k) for k in walk_keys(stripped))
    assert list(stripped) == [k for k in TOP_LEVEL_KEYS if k != "runtime_weaknesses"]


def test_strip_runtime_does_not_mutate_its_input() -> None:
    original = {"runtime_seconds": 1.5, "inner": [{"runtime_x": 2, "y": 3}]}

    stripped = strip_runtime(original)

    assert original == {"runtime_seconds": 1.5, "inner": [{"runtime_x": 2, "y": 3}]}
    assert stripped == {"inner": [{"y": 3}]}


def test_only_deterministic_time_keys_survive_stripping(report: dict[str, object]) -> None:
    surviving = {
        k for k in walk_keys(strip_runtime(report)) if "second" in k or k.endswith("_time")
    } | {k for k in walk_keys(strip_runtime(report)) if "deterministic_time" in k}

    assert surviving <= {"max_deterministic_time", "stage_deterministic_time_max"}


def test_synthetic_sections_carry_the_synthetic_label_and_no_real_label(
    report: dict[str, object],
) -> None:
    for name in SYNTHETIC_SECTIONS:
        text = json.dumps(report[name])
        assert REAL_LABEL not in text, name
        assert WHATIF_LABEL not in text, name
    assert SYNTHETIC_LABEL in json.dumps(report["synthetic_stress"])
    for point_section in report["synthetic_sweeps"].values():  # type: ignore[attr-defined]
        assert SYNTHETIC_LABEL in json.dumps(point_section)


def test_real_sections_never_contain_synthetic_entries(report: dict[str, object]) -> None:
    for name in REAL_SECTIONS:
        text = json.dumps(report[name])
        assert SYNTHETIC_LABEL not in text, name
        assert '"seed"' not in text, name
        kinds = {d["data_kind"] for d in walk_dicts(report[name]) if "data_kind" in d}
        assert kinds <= {"real", "what_if_derived_from_real_demand"}, name
    assert report["real_data_historical"]["label"] == REAL_LABEL  # type: ignore[index]
    assert report["real_data_whatif"]["label"] == WHATIF_LABEL  # type: ignore[index]


def test_synthetic_sections_never_contain_real_entries(report: dict[str, object]) -> None:
    for name in SYNTHETIC_SECTIONS:
        kinds = {d["data_kind"] for d in walk_dicts(report[name]) if "data_kind" in d}
        assert kinds <= {"synthetic"}, name


def test_failure_scopes_do_not_mix_real_and_synthetic(report: dict[str, object]) -> None:
    failures = report["failure_cases"]
    assert isinstance(failures, dict)

    synthetic_scopes = {c["scope"] for c in failures["synthetic"]["cases"]}
    real_scopes = {c["scope"] for c in failures["real_data"]["cases"]}

    assert all(not s.startswith("real_data") for s in synthetic_scopes)
    assert all(s.startswith("real_data") for s in real_scopes)


def test_every_non_optimal_engine_run_in_the_sweeps_is_listed_as_a_failure(
    report: dict[str, object],
) -> None:
    failures = report["failure_cases"]
    assert isinstance(failures, dict)
    listed = {
        (c["scope"], c["point"], c["seed"], c["method"])
        for c in failures["synthetic"]["cases"]
        if c["rule"] == "engine_not_optimal" and c["scope"].startswith("sweep:")
    }
    sweeps = report["synthetic_sweeps"]
    assert isinstance(sweeps, dict)

    seen = set()
    for sweep in sweeps.values():
        for point in sweep["points"]:
            for inst in point["per_instance"]:
                for name, run in inst["runs"].items():
                    is_engine = name not in BASELINE_NAMES
                    if is_engine and run["status"] != "OPTIMAL":
                        seen.add((f"sweep:{sweep['sweep']}", point["point"], inst["seed"], name))

    assert seen == listed


def test_every_instance_row_records_the_digest_each_method_received(
    report: dict[str, object],
) -> None:
    sweeps = report["synthetic_sweeps"]
    assert isinstance(sweeps, dict)

    for sweep in sweeps.values():
        for point in sweep["points"]:
            for inst in point["per_instance"]:
                digests = {run["received_digest"] for run in inst["runs"].values()}
                assert digests == {inst["instance_digest"]}
                assert inst["constraints_identical"] is True
