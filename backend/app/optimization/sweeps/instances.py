"""Grid points and SYNTHETIC instance construction for the three one-factor sweeps.

Every point is the base regime (lot supply 60% of demand, offer capacity 40%, global budget 80% of
the cost to serve all demand, transfer costs as generated) with exactly one factor changed:
- budget: the global budget as a share of the cost of serving all demand;
- supply: total lot supply as a share of total demand;
- transport: a multiplier on every transfer unit cost. The budget stays fixed in cents at its
  value for the unscaled costs, so transport is the only factor that moves.
"""

from dataclasses import dataclass
from fractions import Fraction

from app.optimization.baselines.synthetic import (
    DEFAULT_OVERRIDES,
    GeneratorOverrides,
    Regime,
    generate_problem,
    instance_facts,
)
from app.optimization.models import BPS_SCALE, Problem
from app.optimization.sweeps.grids import (
    BASE_BUDGET_BPS,
    BASE_SUPPLY_BPS,
    BenchmarkPlan,
    base_regime,
)
from app.optimization.sweeps.stats import number

SYNTHETIC_LABEL = "SYNTHETIC (generated, not real data, not real prices)"


@dataclass(frozen=True)
class GridPoint:
    sweep: str
    key: str
    label: str
    value_bps: int
    regime: Regime
    overrides: GeneratorOverrides = DEFAULT_OVERRIDES


def _percent(bps: int) -> str:
    return f"{number(Fraction(bps, 100))}%"


def budget_points(plan: BenchmarkPlan) -> tuple[GridPoint, ...]:
    return tuple(
        GridPoint(
            "budget",
            f"budget_{bps}bps",
            f"global budget = {_percent(bps)} of the cost to serve all demand",
            bps,
            base_regime(f"budget_{bps}bps", budget_bps=bps),
        )
        for bps in plan.budget_grid_bps
    )


def supply_points(plan: BenchmarkPlan) -> tuple[GridPoint, ...]:
    return tuple(
        GridPoint(
            "supply",
            f"supply_{bps}bps",
            f"lot supply = {_percent(bps)} of total demand",
            bps,
            base_regime(f"supply_{bps}bps", supply_bps=bps),
        )
        for bps in plan.supply_grid_bps
    )


def transport_points(plan: BenchmarkPlan) -> tuple[GridPoint, ...]:
    return tuple(
        GridPoint(
            "transport",
            f"transport_{bps}bps",
            f"transfer unit costs x {number(Fraction(bps, BPS_SCALE))}",
            bps,
            base_regime(f"transport_{bps}bps"),
            GeneratorOverrides(transfer_cost_bps=bps),
        )
        for bps in plan.transfer_grid_bps
    )


def fairness_point() -> GridPoint:
    """The fairness-weights sweep runs on the base regime."""
    return GridPoint(
        "fairness_weights",
        "base",
        "base regime: supply 60% of demand, budget 80% of serve-all cost, transfer costs x 1",
        BASE_BUDGET_BPS,
        base_regime("base"),
    )


def scale_point(size_key: str, overrides: GeneratorOverrides) -> GridPoint:
    return GridPoint(
        "scale", size_key, f"scale {size_key}", BASE_SUPPLY_BPS, base_regime(size_key), overrides
    )


def build_problem(point: GridPoint, seed: int) -> Problem:
    return generate_problem(point.regime, seed, point.overrides)


def _mean_or_none(values: list[int]) -> Fraction | None:
    return Fraction(sum(values), len(values)) if values else None


def instance_facts_extended(problem: Problem) -> dict[str, object]:
    """Shape of an instance plus the quantities that show which factor is binding."""
    facts: dict[str, object] = dict(instance_facts(problem))
    costs = [p.unit_cost_cents for p in problem.pairs if p.unit_cost_cents is not None]
    prices = [o.unit_price_cents for o in problem.offers if o.unit_price_cents is not None]
    transfer_mean = _mean_or_none(costs)
    price_mean = _mean_or_none(prices)
    serve_all = int(str(facts["serve_all_cost_cents"]))
    facts["mean_transfer_unit_cost_cents"] = number(transfer_mean)
    facts["mean_offer_price_cents"] = number(price_mean)
    facts["transfers_costlier_than_offers"] = (
        None if transfer_mean is None or price_mean is None else transfer_mean > price_mean
    )
    facts["budget_bps_of_serve_all_cost"] = (
        None
        if problem.global_budget_cents is None or serve_all == 0
        else BPS_SCALE * problem.global_budget_cents // serve_all
    )
    return facts
