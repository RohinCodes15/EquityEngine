"""The methods every run uses: four baselines and engine configurations (frozen specs).

engine_default = staged priority (fairness, fulfillment, cost) = preset "fairness_first";
engine_fulfillment_first = staged priority (fulfillment, cost, fairness) = preset "fulfillment_first"
(now the engine default; these names keep the meaning they have in the stored reports).
Weighted variants keep w_fulfillment = 100 and vary w_cost and w_fairness.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.optimization.baselines.outcome import ALGORITHM_NAMES
from app.optimization.models import Objective, Scenario, SolveConfig, SolveMode, Weights
from app.optimization.sweeps.grids import (
    ENGINE_DEFAULT_PRIORITY,
    AUTO_SCALE_WEIGHTS,
    ENGINE_FULFILLMENT_FIRST_PRIORITY,
    MAX_DETERMINISTIC_TIME,
    PRIORITY_PERMUTATIONS,
    RANDOM_SEED,
    WEIGHT_FULFILLMENT,
    BenchmarkPlan,
)

ENGINE_DEFAULT_NAME = "engine_default"
ENGINE_FULFILLMENT_FIRST_NAME = "engine_fulfillment_first"
COST_FIRST_NAME = "cost_first"
BASELINE_NAMES: tuple[str, ...] = ALGORITHM_NAMES


@dataclass(frozen=True)
class MethodSpec:
    name: str
    kind: Literal["baseline", "engine"]
    mode: SolveMode = "staged"
    priority: tuple[Objective, ...] = ENGINE_DEFAULT_PRIORITY
    weights: Weights | None = None
    floor_bps: int | None = None

    def config(self, scenario: Scenario) -> SolveConfig:
        """The exact SolveConfig the engine receives (deterministic time and seed pre-declared)."""
        if self.kind != "engine":
            raise ValueError(f"{self.name} is a baseline and has no engine config")
        return SolveConfig(
            scenario=scenario,
            mode=self.mode,
            priority=self.priority,
            weights=self.weights or Weights(),
            auto_scale_weights=AUTO_SCALE_WEIGHTS,
            floor_bps=self.floor_bps,
            max_deterministic_time=MAX_DETERMINISTIC_TIME,
            random_seed=RANDOM_SEED,
        )

    def describe(self) -> dict[str, object]:
        if self.kind == "baseline":
            return {"kind": "baseline"}
        described: dict[str, object] = {"kind": "engine", "mode": self.mode}
        if self.mode == "staged":
            described["priority"] = list(self.priority)
        elif self.weights is not None:
            described["weights"] = self.weights.model_dump()
        return described


BASELINE_SPECS: tuple[MethodSpec, ...] = tuple(MethodSpec(n, "baseline") for n in BASELINE_NAMES)
ENGINE_DEFAULT = MethodSpec(ENGINE_DEFAULT_NAME, "engine", priority=ENGINE_DEFAULT_PRIORITY)
ENGINE_FULFILLMENT_FIRST = MethodSpec(
    ENGINE_FULFILLMENT_FIRST_NAME, "engine", priority=ENGINE_FULFILLMENT_FIRST_PRIORITY
)
CORE_SPECS: tuple[MethodSpec, ...] = (*BASELINE_SPECS, ENGINE_DEFAULT, ENGINE_FULFILLMENT_FIRST)
ENGINE_NAMES: tuple[str, ...] = (ENGINE_DEFAULT_NAME, ENGINE_FULFILLMENT_FIRST_NAME)


def staged_spec(priority: tuple[Objective, ...]) -> MethodSpec:
    """The two declared engine configs keep their names; other permutations are named by order."""
    if priority == ENGINE_DEFAULT_PRIORITY:
        return ENGINE_DEFAULT
    if priority == ENGINE_FULFILLMENT_FIRST_PRIORITY:
        return ENGINE_FULFILLMENT_FIRST
    return MethodSpec(f"staged_{'_'.join(priority)}", "engine", priority=priority)


def weighted_spec(weight_cost: int, weight_fairness: int) -> MethodSpec:
    weights = Weights(fulfillment=WEIGHT_FULFILLMENT, cost=weight_cost, fairness=weight_fairness)
    return MethodSpec(
        f"weighted_c{weight_cost}_f{weight_fairness}", "engine", mode="weighted", weights=weights
    )


def with_floor(spec: MethodSpec, floor_bps: int) -> MethodSpec:
    return MethodSpec(
        spec.name, spec.kind, spec.mode, spec.priority, spec.weights, floor_bps=floor_bps
    )


def weighted_grid_specs(plan: BenchmarkPlan) -> tuple[MethodSpec, ...]:
    return tuple(
        weighted_spec(wc, wf) for wc in plan.weight_cost_grid for wf in plan.weight_fairness_grid
    )


def permutation_specs() -> tuple[MethodSpec, ...]:
    return tuple(staged_spec(p) for p in PRIORITY_PERMUTATIONS)


def fairness_sweep_specs(plan: BenchmarkPlan) -> tuple[MethodSpec, ...]:
    """Baselines once per instance as reference, then 10 weighted and 6 staged engine variants."""
    return (*BASELINE_SPECS, *weighted_grid_specs(plan), *permutation_specs())


def engine_names(specs: Sequence[MethodSpec]) -> tuple[str, ...]:
    return tuple(s.name for s in specs if s.kind == "engine")
