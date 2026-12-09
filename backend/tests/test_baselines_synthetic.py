"""The seeded SYNTHETIC generator: determinism, declared regimes and size limits."""

import pytest

from app.optimization.baselines.synthetic import (
    DEVICE_TYPES,
    MAX_ENTITIES,
    MAX_LOTS,
    MAX_REQUESTS,
    OFFER_PRICE_CENTS,
    REGIMES,
    TRANSFER_BASE_CENTS,
    TRANSFER_JITTER_CENTS,
    Regime,
    generate_problem,
    instance_facts,
    serve_all_cost_cents,
)

SEEDS = range(1, 21)
BPS = 10_000


def _regime(name: str) -> Regime:
    return next(r for r in REGIMES if r.name == name)


def test_three_declared_regimes() -> None:
    assert [r.name for r in REGIMES] == ["scarce_supply", "balanced", "budget_constrained"]
    assert [r.supply_bps for r in REGIMES] == [2500, 6000, 4000]
    assert REGIMES[2].budget_bps_of_serve_all_cost == 3000


@pytest.mark.parametrize("regime", REGIMES, ids=lambda r: r.name)
def test_same_seed_gives_identical_problems(regime: Regime) -> None:
    for seed in (1, 7, 20):
        assert generate_problem(regime, seed) == generate_problem(regime, seed)


def test_different_seeds_give_different_problems() -> None:
    regime = REGIMES[0]

    assert generate_problem(regime, 1) != generate_problem(regime, 2)


@pytest.mark.parametrize("regime", REGIMES, ids=lambda r: r.name)
def test_instances_stay_small_enough_for_the_solver(regime: Regime) -> None:
    for seed in SEEDS:
        prob = generate_problem(regime, seed)
        assert 1 <= len(prob.lots) <= MAX_LOTS
        assert 1 <= len(prob.requests) <= MAX_REQUESTS
        assert len({r.entity_id for r in prob.requests}) <= MAX_ENTITIES
        assert all(lot.quantity > 0 for lot in prob.lots)
        assert all(r.quantity > 0 for r in prob.requests)
        assert {r.device_type for r in prob.requests} <= set(DEVICE_TYPES)


@pytest.mark.parametrize("regime", REGIMES, ids=lambda r: r.name)
def test_supply_matches_the_regime_fraction_of_demand(regime: Regime) -> None:
    for seed in SEEDS:
        facts = instance_facts(generate_problem(regime, seed))
        gap = abs(facts["lot_supply_bps_of_demand"] - regime.supply_bps)
        assert gap <= 100  # integer apportionment per device type


@pytest.mark.parametrize("regime", REGIMES, ids=lambda r: r.name)
def test_every_cost_is_known_and_inside_the_declared_ranges(regime: Regime) -> None:
    for seed in SEEDS:
        prob = generate_problem(regime, seed)
        assert prob.offers
        low, high = OFFER_PRICE_CENTS
        for o in prob.offers:
            assert o.unit_price_cents is not None and low <= o.unit_price_cents <= high
            assert o.capacity > 0
        for p in prob.pairs:
            assert p.unit_cost_cents is not None
            base = TRANSFER_BASE_CENTS[p.geo_tier]
            assert base <= p.unit_cost_cents <= base + TRANSFER_JITTER_CENTS
            assert p.tier in {"verified_current", "candidate_current"}


def test_budget_is_the_declared_share_of_the_cost_of_serving_all_demand() -> None:
    for regime in REGIMES:
        for seed in SEEDS:
            prob = generate_problem(regime, seed)
            serve_all = serve_all_cost_cents(prob.model_copy(update={"global_budget_cents": None}))
            expected = serve_all * regime.budget_bps_of_serve_all_cost // BPS
            assert prob.global_budget_cents == expected
            assert expected > 0


def test_serve_all_cost_uses_the_cheapest_known_option_per_request() -> None:
    from optimization_helpers import lot, offer, pair, problem, request

    prob = problem(
        lots=[lot("L1", 5)],
        requests=[request("r1", "A", 10), request("r2", "A", 4)],
        pairs=[pair("L1", "r1", cost=30)],
        offers=[offer("O1", 50, 70)],
    )

    # r1: min(30, 70) * 10 = 300; r2: only the offer, 70 * 4 = 280
    assert serve_all_cost_cents(prob) == 580


def test_generated_requests_are_not_pre_sorted_by_need() -> None:
    prob = generate_problem(REGIMES[1], 3)
    quantities = [r.quantity for r in prob.requests]

    assert quantities != sorted(quantities)
    assert quantities != sorted(quantities, reverse=True)


def test_facts_report_the_instance_shape() -> None:
    facts = instance_facts(generate_problem(REGIMES[2], 1))

    assert set(facts) >= {
        "n_lots",
        "n_requests",
        "n_entities",
        "n_offers",
        "n_pairs",
        "total_demand_units",
        "total_lot_units",
        "total_offer_capacity",
        "serve_all_cost_cents",
        "global_budget_cents",
    }
