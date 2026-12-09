import random

import pytest
from optimization_helpers import (
    SOLVED,
    lot,
    pair,
    problem,
    random_problem,
    request,
    two_entity_one_lot,
    unknown_cost_in_play,
    verify_result,
)

from app.optimization.engine import solve
from app.optimization.models import SolveConfig, Weights
from app.optimization.results import REPLAY_LABEL

SEEDS = list(range(36))


def _config_for(seed: int) -> SolveConfig:
    rng = random.Random(seed)
    return SolveConfig(
        scenario=rng.choice(["current", "historical_replay"]),
        mode=rng.choice(["staged", "weighted"]),
        priority=rng.choice(
            [("fairness", "fulfillment", "cost"), ("fulfillment", "fairness", "cost")]
        ),
        weights=Weights(
            fulfillment=rng.randint(1, 5), cost=rng.randint(0, 2), fairness=rng.randint(0, 3)
        ),
    )


@pytest.mark.parametrize("seed", SEEDS)
def test_random_problem_conserves_inventory_and_demand(seed: int) -> None:
    prob = random_problem(seed)
    config = _config_for(seed)

    result = solve(prob, config)

    budget_set = prob.global_budget_cents is not None
    if budget_set and unknown_cost_in_play(prob, config.scenario):
        assert result.status == "BUDGET_NOT_EVALUABLE"
        return
    assert result.status in SOLVED
    verify_result(prob, result)


def test_random_suite_actually_solves_most_problems() -> None:
    statuses = [solve(random_problem(s), _config_for(s)).status for s in SEEDS]

    assert sum(status in SOLVED for status in statuses) >= 24
    assert sum(status == "BUDGET_NOT_EVALUABLE" for status in statuses) >= 1


def test_replay_pairs_never_appear_in_a_current_run() -> None:
    prob = problem(
        [lot("L1", 20)],
        [request("r_now", "A", 5), request("r_past", "B", 5)],
        [
            pair("L1", "r_now", tier="candidate_current"),
            pair("L1", "r_past", tier="historical_replay"),
        ],
    )

    result = solve(prob, SolveConfig(scenario="current"))

    verify_result(prob, result)
    assert {d.request_id for d in result.decisions} == {"r_now"}
    assert all(d.tier != "historical_replay" for d in result.decisions)
    assert any("historical_replay" in w for w in result.warnings)


def test_current_pairs_never_appear_in_a_replay_run_and_label_is_counterfactual() -> None:
    prob = problem(
        [lot("L1", 20)],
        [request("r_now", "A", 5), request("r_past", "B", 5)],
        [
            pair("L1", "r_now", tier="verified_current"),
            pair("L1", "r_past", tier="historical_replay"),
        ],
    )

    result = solve(prob, SolveConfig(scenario="historical_replay"))

    verify_result(prob, result)
    assert {d.request_id for d in result.decisions} == {"r_past"}
    assert result.scenario == "historical_replay"
    assert result.scenario_label == REPLAY_LABEL
    assert any("counterfactual" in w.lower() for w in result.warnings)


@pytest.mark.parametrize("seed", [3, 11, 19, 27])
def test_same_input_twice_gives_identical_json(seed: int) -> None:
    prob = random_problem(seed)
    config = _config_for(seed)

    first = solve(prob, config).to_json()
    second = solve(prob, config).to_json()

    assert first == second


@pytest.mark.parametrize("mode", ["staged", "weighted"])
def test_known_cost_run_is_identical_twice(mode: str) -> None:
    prob = two_entity_one_lot(cost=4)
    config = SolveConfig(mode="staged" if mode == "staged" else "weighted")

    assert solve(prob, config).to_json() == solve(prob, config).to_json()


def test_result_is_json_serializable_and_round_trips() -> None:
    import json

    result = solve(two_entity_one_lot(cost=4))

    decoded = json.loads(result.to_json())

    assert decoded["status"] == "OPTIMAL"
    assert decoded["scenario"] == "current"
    assert "requester entity" in decoded["entity_label"]
    assert "wall_time_seconds" not in decoded["stages"][0]
