"""Grid declarations are fixed: values, seeds, weights and directions."""

import dataclasses

from app.optimization.baselines.aggregate import METRIC_DIRECTIONS
from app.optimization.sweeps import grids
from app.optimization.sweeps.instances import (
    budget_points,
    build_problem,
    supply_points,
    transport_points,
)
from app.optimization.sweeps.methods import (
    ENGINE_DEFAULT,
    ENGINE_FULFILLMENT_FIRST,
    fairness_sweep_specs,
    permutation_specs,
    weighted_grid_specs,
)

PLAN = grids.DEFAULT_PLAN


def test_sweep_grids_have_the_declared_values() -> None:
    assert grids.BUDGET_GRID_BPS == (500, 1_000, 2_000, 3_000, 5_000, 8_000, 10_000, 20_000)
    assert grids.SUPPLY_GRID_BPS == (500, 1_000, 2_500, 4_000, 6_000, 8_000, 10_000, 15_000)
    assert grids.TRANSFER_GRID_BPS == (0, 5_000, 10_000, 20_000, 40_000, 80_000, 160_000)
    assert grids.WEIGHT_FULFILLMENT == 100
    assert grids.WEIGHT_COST_GRID == (0, 1)
    assert grids.WEIGHT_FAIRNESS_GRID == (0, 1, 10, 100, 1_000)


def test_seeds_and_statistics_constants_are_fixed() -> None:
    assert grids.SWEEP_SEEDS == tuple(range(1, 11))
    assert grids.BOOTSTRAP_RESAMPLES == 2_000
    assert grids.BOOTSTRAP_SEED == 20_261_209
    assert grids.MAX_DETERMINISTIC_TIME == 10.0
    assert grids.RANDOM_SEED == 1


def test_base_regime_is_balanced_with_declared_shares() -> None:
    assert (grids.BASE_SUPPLY_BPS, grids.BASE_BUDGET_BPS, grids.BASE_TRANSFER_BPS) == (
        6_000,
        8_000,
        10_000,
    )


def test_scale_sizes_are_the_declared_four() -> None:
    triples = [(s.lots, s.requests, s.entities) for s in grids.SCALE_SIZES]

    assert triples == [(12, 40, 10), (30, 100, 20), (60, 200, 40), (120, 400, 60)]


def test_default_plan_points_cover_every_grid_value_once() -> None:
    assert [p.value_bps for p in budget_points(PLAN)] == list(grids.BUDGET_GRID_BPS)
    assert [p.value_bps for p in supply_points(PLAN)] == list(grids.SUPPLY_GRID_BPS)
    assert [p.value_bps for p in transport_points(PLAN)] == list(grids.TRANSFER_GRID_BPS)


def test_one_factor_varies_at_a_time() -> None:
    for point in budget_points(PLAN):
        assert point.regime.supply_bps == grids.BASE_SUPPLY_BPS
        assert point.overrides.transfer_cost_bps == grids.BASE_TRANSFER_BPS
    for point in supply_points(PLAN):
        assert point.regime.budget_bps_of_serve_all_cost == grids.BASE_BUDGET_BPS
    for point in transport_points(PLAN):
        assert point.regime.supply_bps == grids.BASE_SUPPLY_BPS
        assert point.regime.budget_bps_of_serve_all_cost == grids.BASE_BUDGET_BPS


def test_sweep_instances_stay_inside_the_declared_size_limits() -> None:
    for point in (*budget_points(PLAN)[:2], *supply_points(PLAN)[:2], *transport_points(PLAN)[:2]):
        for seed in (1, 2, 3):
            problem = build_problem(point, seed)
            assert len(problem.lots) <= 12
            assert len(problem.requests) <= 40
            assert len({r.entity_id for r in problem.requests}) <= 10
            assert len({r.device_type for r in problem.requests}) <= 3


def test_weighted_grid_is_ten_settings_with_fulfillment_100() -> None:
    specs = weighted_grid_specs(PLAN)

    assert len(specs) == 10
    assert {(s.weights.cost, s.weights.fairness) for s in specs if s.weights} == {
        (c, f) for c in (0, 1) for f in (0, 1, 10, 100, 1_000)
    }
    assert all(s.weights and s.weights.fulfillment == 100 for s in specs)


def test_six_priority_permutations_include_the_two_named_engines() -> None:
    specs = permutation_specs()

    assert len(specs) == 6
    assert len({s.priority for s in specs}) == 6
    assert ENGINE_DEFAULT in specs and ENGINE_FULFILLMENT_FIRST in specs
    assert ENGINE_DEFAULT.priority == ("fairness", "fulfillment", "cost")
    assert ENGINE_FULFILLMENT_FIRST.priority == ("fulfillment", "cost", "fairness")


def test_fairness_sweep_has_four_baselines_ten_weighted_and_six_staged() -> None:
    specs = fairness_sweep_specs(PLAN)

    assert [s.kind for s in specs].count("baseline") == 4
    assert len(specs) == 20
    assert len({s.name for s in specs}) == 20


def test_engine_config_carries_the_declared_limits() -> None:
    config = ENGINE_DEFAULT.config("current")

    assert config.max_deterministic_time == grids.MAX_DETERMINISTIC_TIME
    assert config.random_seed == grids.RANDOM_SEED
    assert config.scenario == "current"


def test_new_metric_directions_agree_with_the_baseline_benchmark() -> None:
    for name, direction in grids.PAIRED_METRICS.items():
        if name in METRIC_DIRECTIONS:
            assert METRIC_DIRECTIONS[name] == direction


def test_plan_is_frozen() -> None:
    try:
        PLAN.sweep_seeds = (1,)  # type: ignore[misc]
    except dataclasses.FrozenInstanceError:
        return
    raise AssertionError("BenchmarkPlan must be frozen")
