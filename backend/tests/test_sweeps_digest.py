"""The canonical digest: equal for every method, different when anything about the problem differs."""

from optimization_helpers import lot, pair, problem, request
from sweeps_helpers import small_priced_problem

from app.optimization.models import Problem
from app.optimization.prepare import prepare
from app.optimization.sweeps.digest import canonical_form, prepared_digest, problem_digest
from app.optimization.sweeps.methods import CORE_SPECS
from app.optimization.sweeps.runner import Timing, run_instance

SHA256_HEX_LENGTH = 64


def test_digest_is_a_sha256_hex_string_and_repeatable() -> None:
    first = problem_digest(small_priced_problem(), "current")

    assert len(first) == SHA256_HEX_LENGTH
    assert first == problem_digest(small_priced_problem(), "current")
    assert first == prepared_digest(prepare(small_priced_problem(), "current"))


def test_every_method_receives_the_instance_digest() -> None:
    instance = run_instance(small_priced_problem(), "current", CORE_SPECS, None, Timing(1, 1))

    received = {name: run.received_digest for name, run in instance.runs.items()}

    assert len(received) == len(CORE_SPECS)
    assert set(received.values()) == {instance.instance_digest}


def test_digest_changes_when_a_quantity_changes() -> None:
    base = small_priced_problem()
    smaller_lot = problem(
        lots=[lot("L1", 9)],
        requests=list(base.requests),
        pairs=list(base.pairs),
        offers=list(base.offers),
    )

    assert problem_digest(base, "current") != problem_digest(smaller_lot, "current")


def test_digest_changes_when_a_transfer_cost_changes() -> None:
    base = small_priced_problem()
    dearer = problem(
        lots=list(base.lots),
        requests=list(base.requests),
        pairs=[pair("L1", "r1", cost=101), pair("L1", "r2", cost=100)],
        offers=list(base.offers),
    )

    assert problem_digest(base, "current") != problem_digest(dearer, "current")


def test_digest_changes_with_the_budget() -> None:
    base = small_priced_problem()
    budgeted = base.model_copy(update={"global_budget_cents": 1000})

    assert problem_digest(base, "current") != problem_digest(budgeted, "current")


def test_digest_changes_with_the_scenario() -> None:
    prob: Problem = small_priced_problem()

    assert problem_digest(prob, "current") != problem_digest(prob, "historical_replay")


def test_canonical_form_lists_every_constraint_input() -> None:
    form = canonical_form(prepare(small_priced_problem(), "current"))

    assert set(form) == {
        "scenario",
        "lots",
        "requests",
        "offers",
        "pairs",
        "global_budget_cents",
        "entity_budgets",
    }
    assert len(form["lots"]) == 1  # type: ignore[arg-type]
    assert len(form["requests"]) == 2  # type: ignore[arg-type]


def test_request_order_in_the_input_does_not_change_the_digest() -> None:
    base = small_priced_problem()
    reordered = problem(
        lots=list(base.lots),
        requests=list(reversed(base.requests)),
        pairs=list(base.pairs),
        offers=list(base.offers),
    )

    assert problem_digest(base, "current") == problem_digest(reordered, "current")


def test_unrelated_extra_request_changes_the_digest() -> None:
    base = small_priced_problem()
    extra = problem(
        lots=list(base.lots),
        requests=[*base.requests, request("r3", "C", 1)],
        pairs=list(base.pairs),
        offers=list(base.offers),
    )

    assert problem_digest(base, "current") != problem_digest(extra, "current")
