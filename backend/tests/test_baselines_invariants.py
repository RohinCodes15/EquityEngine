"""Invariants of all four baselines over seeded random problems (>= 30 seeds)."""

import pytest
from baseline_helpers import (
    SEEDS,
    budget_blocked,
    random_baseline_problem,
    scenario_for,
    verify_outcome,
)

from app.optimization.baselines.algorithms import run_baseline
from app.optimization.baselines.evaluation import evaluate
from app.optimization.baselines.outcome import ALGORITHM_NAMES
from app.optimization.prepare import prepare


@pytest.mark.parametrize("name", ALGORITHM_NAMES)
@pytest.mark.parametrize("seed", SEEDS)
def test_random_problem_respects_every_constraint(name: str, seed: int) -> None:
    prob = random_baseline_problem(seed)
    scenario = scenario_for(seed)

    outcome = run_baseline(name, prob, scenario, None)

    if budget_blocked(prob, scenario):
        assert outcome.status == "BUDGET_NOT_EVALUABLE"
        assert outcome.decisions == ()
        return
    assert outcome.status == "COMPLETED"
    verify_outcome(prob, scenario, outcome)
    evaluation = evaluate(prepare(prob, scenario), outcome.decisions)
    assert evaluation.violations == ()


def test_invariant_suite_is_not_vacuous() -> None:
    allocating = 0
    budget_checked = 0
    blocked = 0
    for seed in SEEDS:
        prob = random_baseline_problem(seed)
        scenario = scenario_for(seed)
        outcome = run_baseline("fcfs", prob, scenario, None)
        blocked += outcome.status == "BUDGET_NOT_EVALUABLE"
        allocating += bool(outcome.decisions)
        has_budget = prob.global_budget_cents is not None or bool(prob.entity_budgets)
        budget_checked += has_budget and bool(outcome.decisions)

    assert len(SEEDS) >= 30
    assert allocating >= 15
    assert budget_checked >= 8
    assert blocked >= 3


@pytest.mark.parametrize("name", ALGORITHM_NAMES)
def test_identical_input_gives_identical_outcomes(name: str) -> None:
    for seed in SEEDS[:12]:
        prob = random_baseline_problem(seed)
        scenario = scenario_for(seed)

        first = run_baseline(name, prob, scenario, None)
        second = run_baseline(name, prob, scenario, None)

        assert first == second
        assert first.model_dump_json() == second.model_dump_json()


def test_inputs_are_not_modified() -> None:
    prob = random_baseline_problem(5)
    snapshot = prob.model_dump_json()

    for name in ALGORITHM_NAMES:
        run_baseline(name, prob, "current", None)

    assert prob.model_dump_json() == snapshot


def test_a_budget_that_binds_is_actually_spent_down() -> None:
    binding = 0
    for seed in SEEDS:
        prob = random_baseline_problem(seed)
        scenario = scenario_for(seed)
        if budget_blocked(prob, scenario) or prob.global_budget_cents in (None, 0):
            continue
        outcome = run_baseline("cost_first", prob, scenario, None)
        spend = sum(d.cost_cents or 0 for d in outcome.decisions)
        binding += spend > 0
    assert binding >= 3
