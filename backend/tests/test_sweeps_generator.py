"""Optional generator parameters must not change the default output (SYNTHETIC fixtures)."""

import hashlib
import json
from pathlib import Path

import pytest

from app.optimization.baselines.synthetic import (
    DEFAULT_OVERRIDES,
    REGIMES,
    GeneratorOverrides,
    generate_problem,
    instance_facts,
)
from app.optimization.sweeps.grids import ScaleSize, base_regime

# SHA-256 of generate_problem(regime, seed).model_dump_json() over the three regimes and seeds
# 1..40, computed with the original generator BEFORE the optional parameters were added.
ORIGINAL_GENERATOR_SHA256 = "71905445de5008b3323d41f138c384701b341a0fc45e1711d57b3d4c6c16e17a"
BASELINE_REPORT = Path(__file__).resolve().parents[2] / "reports" / "baseline_results.json"


def test_default_output_is_byte_identical_to_the_original_generator() -> None:
    digest = hashlib.sha256()
    for regime in REGIMES:
        for seed in range(1, 41):
            digest.update(generate_problem(regime, seed).model_dump_json().encode())

    assert digest.hexdigest() == ORIGINAL_GENERATOR_SHA256


def test_explicit_default_overrides_equal_no_overrides() -> None:
    for regime in REGIMES:
        assert generate_problem(regime, 3, GeneratorOverrides()) == generate_problem(regime, 3)
        assert generate_problem(regime, 3, DEFAULT_OVERRIDES) == generate_problem(regime, 3)


@pytest.mark.skipif(not BASELINE_REPORT.is_file(), reason="baseline report not present")
def test_default_output_matches_the_facts_in_the_existing_baseline_report() -> None:
    report = json.loads(BASELINE_REPORT.read_text(encoding="utf-8"))
    for regime in REGIMES:
        rows = report["synthetic"]["regimes"][regime.name]["per_instance"]
        for row in rows:
            facts = instance_facts(generate_problem(regime, row["seed"]))
            assert facts == row["facts"]


def test_transfer_multiplier_scales_costs_and_keeps_the_budget_fixed() -> None:
    regime = base_regime("t")
    base = generate_problem(regime, 4)

    doubled = generate_problem(regime, 4, GeneratorOverrides(transfer_cost_bps=20_000))
    free = generate_problem(regime, 4, GeneratorOverrides(transfer_cost_bps=0))

    assert doubled.global_budget_cents == base.global_budget_cents == free.global_budget_cents
    assert doubled.offers == base.offers and doubled.lots == base.lots
    for p0, p2, pz in zip(base.pairs, doubled.pairs, free.pairs, strict=True):
        assert (p0.lot_id, p0.request_id) == (p2.lot_id, p2.request_id)
        assert p0.unit_cost_cents is not None
        assert p2.unit_cost_cents == p0.unit_cost_cents * 2
        assert pz.unit_cost_cents == 0


def test_half_multiplier_floors_to_whole_cents() -> None:
    base = generate_problem(base_regime("t"), 5)

    half = generate_problem(base_regime("t"), 5, GeneratorOverrides(transfer_cost_bps=5_000))

    for p0, ph in zip(base.pairs, half.pairs, strict=True):
        assert p0.unit_cost_cents is not None
        assert ph.unit_cost_cents == p0.unit_cost_cents // 2


@pytest.mark.parametrize(
    ("lots", "requests", "entities"), [(12, 40, 10), (30, 100, 20), (60, 200, 40)]
)
def test_scale_override_gives_the_declared_size(lots: int, requests: int, entities: int) -> None:
    size = ScaleSize(lots, requests, entities, (1,))

    problem = generate_problem(base_regime("s"), 1, size.overrides())

    assert len(problem.requests) == requests
    assert len(problem.lots) == lots
    assert len({r.entity_id for r in problem.requests}) <= entities


@pytest.mark.parametrize(
    "kwargs",
    [
        {"transfer_cost_bps": -1},
        {"device_types": ()},
        {"request_count": (5, 2)},
        {"lots_per_device_type": (0, 3)},
        {"entity_count": (3, 1)},
        {"offers_per_device_type": (3, 1)},
    ],
)
def test_invalid_overrides_raise_a_value_error(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        GeneratorOverrides(**kwargs)  # type: ignore[arg-type]


def test_scale_size_rejects_odd_lot_counts() -> None:
    with pytest.raises(ValueError, match="even"):
        ScaleSize(13, 40, 10, (1,))
