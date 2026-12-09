"""Tiny benchmark plan and fixtures for the sweeps tests (SYNTHETIC data only).

The micro plan keeps every code path of the real run (all four sweeps, both stress parts, both
real-data parts) but uses few grid points, one or two seeds and small instances, so a full report
builds in a few seconds. It never touches reports/.
"""

import functools
from dataclasses import replace

from optimization_helpers import lot, offer, pair, problem, request

from app.optimization.baselines.benchmark import RealScenarioInput
from app.optimization.models import Problem
from app.optimization.sweeps.grids import DEFAULT_PLAN, BenchmarkPlan, RepeatPolicy, ScaleSize
from app.optimization.sweeps.results import build_report, serialize

MICRO_PLAN: BenchmarkPlan = replace(
    DEFAULT_PLAN,
    sweep_seeds=(1, 2),
    fairness_seeds=(7,),
    budget_grid_bps=(500, 8000),
    supply_grid_bps=(6000, 15000),
    transfer_grid_bps=(0, 160000),
    weight_cost_grid=(0, 1),
    weight_fairness_grid=(0, 100),
    scale_sizes=(ScaleSize(12, 40, 10, (1,)),),
    whatif_percent_grid=(50, 100),
    repeats=RepeatPolicy(
        baselines=1,
        sweeps=1,
        weight_grid=1,
        scale_small=1,
        scale_large=1,
        degenerate=2,
        real_data=1,
    ),
    bootstrap_resamples=200,
)


def real_stand_in() -> RealScenarioInput:
    """One lot of 20 units and three requests (12, 9, 7): a stand-in for the real input shape.

    It is built in the test, not read from data/, and is only ever used to exercise the
    real-data code path.
    """
    prob = problem(
        lots=[lot("L1", 20)],
        requests=[request("ra", "A", 12), request("rb", "B", 9), request("rc", "C", 7)],
        pairs=[pair("L1", "ra"), pair("L1", "rb"), pair("L1", "rc")],
    )
    return RealScenarioInput("current", prob, ("rb", "ra", "rc"))


def small_priced_problem() -> Problem:
    """Two requests of 10, one lot of 10 (transfer 100/unit), offers 50 @ 300 and 50 @ 250.

    Serving all 20 units costs 10 x 100 + 10 x 250 = 3500 cents.
    """
    return problem(
        lots=[lot("L1", 10)],
        requests=[request("r1", "A", 10), request("r2", "B", 10)],
        pairs=[pair("L1", "r1", cost=100), pair("L1", "r2", cost=100)],
        offers=[offer("O1", 50, 300), offer("O2", 50, 250)],
    )


@functools.cache
def micro_report_text() -> str:
    """The serialized micro report, built once per test session."""
    return serialize(build_report(MICRO_PLAN, [real_stand_in()]))
