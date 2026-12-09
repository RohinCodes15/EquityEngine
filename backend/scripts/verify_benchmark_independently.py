"""Independent re-check of reports/benchmark_results.json (read-only, standard library maths).

Run from backend/:  python scripts/verify_benchmark_independently.py

It re-derives two things without using app.optimization.sweeps (no digest, runner, costs or stats
code; only the SYNTHETIC generator and the algorithms to obtain decisions):
1. One instance (budget sweep, the 80%-budget grid point, seed 1): rebuild the problem, call
   every method again, and recompute units, fulfillment_bps, total cost, cost per unit and the
   savings against all-purchase from the raw decisions with its own arithmetic.
2. One bootstrap interval: rebuild the paired differences of engine_default versus fcfs on
   min_fairness_bps from the per-instance JSON values and recompute the mean, the percentile
   interval and the verdict with its own bootstrap.
Exit code 0 only if every comparison matches.
"""

import json
import random
import sys
from fractions import Fraction
from pathlib import Path

from app.optimization.baselines.algorithms import run_baseline
from app.optimization.baselines.synthetic import Regime, generate_problem
from app.optimization.engine import solve
from app.optimization.models import Problem, SolveConfig, Weights

REPORT = Path(__file__).resolve().parents[2] / "docs" / "reports" / "benchmark_results.json"
BUDGET_POINT_BPS = 8_000
SEED = 1
BOOTSTRAP_SEED = 20_261_209
RESAMPLES = 2_000
BPS = 10_000
BASELINES = ("fcfs", "cost_first", "highest_need_first", "purchase_only")
CHECKED_METRICS = (
    "units_fulfilled",
    "fulfillment_bps",
    "total_cost_cents",
    "cost_per_fulfilled_unit_cents",
    "savings_vs_all_purchase_cents",
)

failures: list[str] = []


def check(label: str, recomputed: object, reported: object) -> None:
    ok = recomputed == reported
    print(f"{'PASS' if ok else 'FAIL'}  {label}: recomputed={recomputed!r} reported={reported!r}")
    if not ok:
        failures.append(label)


def exact(value: Fraction) -> int | str:
    return value.numerator if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def recompute(problem: Problem, decisions: list) -> dict[str, object]:  # type: ignore[type-arg]
    """Metrics from the decisions alone, with unit costs taken from the problem, not the decision."""
    device = {r.request_id: r.device_type for r in problem.requests}
    pair_cost = {(p.lot_id, p.request_id): p.unit_cost_cents for p in problem.pairs}
    offer_price = {o.offer_id: o.unit_price_cents for o in problem.offers}
    cheapest: dict[str, int] = {}
    for o in problem.offers:
        if o.unit_price_cents is not None:
            cheapest[o.device_type] = min(
                cheapest.get(o.device_type, o.unit_price_cents), o.unit_price_cents
            )
    units = sum(d.quantity for d in decisions)
    cost = 0
    value = 0
    value_known = True
    for d in decisions:
        unit = (
            pair_cost[(d.lot_id, d.request_id)] if d.kind == "transfer" else offer_price[d.offer_id]
        )
        cost += d.quantity * unit
        if device[d.request_id] in cheapest:
            value += d.quantity * cheapest[device[d.request_id]]
        else:
            value_known = False
    demand = sum(r.quantity for r in problem.requests)
    return {
        "units_fulfilled": units,
        "fulfillment_bps": BPS * units // demand,
        "total_cost_cents": cost,
        "cost_per_fulfilled_unit_cents": exact(Fraction(cost, units)) if units else None,
        "savings_vs_all_purchase_cents": (value - cost) if value_known else None,
    }


def check_instance(report: dict) -> None:  # type: ignore[type-arg]
    point = next(
        p
        for p in report["synthetic_sweeps"]["budget"]["points"]
        if p["value_bps"] == BUDGET_POINT_BPS
    )
    row = next(i for i in point["per_instance"] if i["seed"] == SEED)
    regime = Regime(
        "rebuild",
        point["regime"]["lot_supply_bps_of_demand"],
        point["regime"]["offer_capacity_bps_of_demand"],
        point["regime"]["global_budget_bps_of_serve_all_cost"],
        "rebuild",
    )
    problem = generate_problem(regime, SEED)
    print(
        f"-- instance: budget {BUDGET_POINT_BPS} bps, seed {SEED}, digest {row['instance_digest'][:16]}"
    )
    decisions = {name: run_baseline(name, problem, "current", None).decisions for name in BASELINES}
    config = SolveConfig(
        scenario="current",
        mode="staged",
        priority=("fairness", "fulfillment", "cost"),
        weights=Weights(),
        max_deterministic_time=10.0,
        random_seed=1,
    )
    decisions["engine_default"] = solve(problem, config).decisions
    for name, made in decisions.items():
        mine = recompute(problem, list(made))
        reported = row["runs"][name]["metrics"]
        for metric in CHECKED_METRICS:
            check(f"{name}.{metric}", mine[metric], reported[metric])


def own_bootstrap(diffs: list[float]) -> tuple[float, float]:
    if len(set(diffs)) == 1:
        return diffs[0], diffs[0]
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(diffs)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(RESAMPLES))
    return means[RESAMPLES * 250 // BPS], means[RESAMPLES * 9_750 // BPS - 1]


def value_of(raw: object) -> Fraction:
    return Fraction(str(raw))


def check_bootstrap(report: dict) -> None:  # type: ignore[type-arg]
    point = next(
        p
        for p in report["synthetic_sweeps"]["budget"]["points"]
        if p["value_bps"] == BUDGET_POINT_BPS
    )
    metric = "min_fairness_bps"
    diffs = [
        float(
            value_of(i["runs"]["engine_default"]["metrics"][metric])
            - value_of(i["runs"]["fcfs"]["metrics"][metric])
        )
        for i in point["per_instance"]
    ]
    cell = point["paired"]["engine_default"]["fcfs"][metric]
    low, high = own_bootstrap(diffs)
    mean = sum(diffs) / len(diffs)
    print(f"-- bootstrap: engine_default - fcfs on {metric}, n={len(diffs)}, diffs={diffs}")
    check("paired.n", len(diffs), cell["n_paired"])
    check("paired.mean", round(mean, 4), cell["mean_paired_difference"])
    check("paired.ci95_low", round(low, 4), cell["ci95_low"])
    check("paired.ci95_high", round(high, 4), cell["ci95_high"])
    wins = sum(1 for d in diffs if d > 0)
    ties = sum(1 for d in diffs if d == 0)
    check(
        "paired.win/tie/loss",
        (wins, ties, len(diffs) - wins - ties),
        (cell["win"], cell["tie"], cell["loss"]),
    )
    expected = (
        "improves"
        if low > 0
        else "loses"
        if high < 0
        else "tie"
        if not any(diffs)
        else "inconclusive"
    )
    check("paired.verdict", expected, cell["verdict"])


def main() -> int:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    check_instance(report)
    check_bootstrap(report)
    print(f"{'ALL MATCH' if not failures else 'MISMATCHES: ' + ', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
