"""Status, runtime, limitations and trade-offs of one solve.

Everything here is deterministic (same input, same output) except the fields marked
``exclude=True``: measured wall time is available as a Python attribute and is printed by the
CLI, but it is never written to JSON, so identical inputs give byte-identical files.
"""

from pydantic import Field

from app.optimization.models import FrozenModel, Objective, PriorityPreset
from app.optimization.statuses import LimitHit, OverallStatus, StageStatus


class SolveLimits(FrozenModel):
    """Limits applied to every single CP-SAT solve (each stage is one solve)."""

    max_deterministic_time: float
    max_wall_seconds: float
    random_seed: int
    num_workers: int = 1


class StageOutcome(FrozenModel):
    name: str
    status: StageStatus
    timed_out: bool
    limit_hit: LimitHit | None = None
    deterministic_time: float = 0.0
    wall_time_seconds: float = Field(default=0.0, exclude=True)


class TradeOffs(FrozenModel):
    """What the chosen priority bought and what it cost, from the plan that was found."""

    priority: tuple[Objective, ...] | None
    preset: PriorityPreset | None
    prioritized: str
    units_fulfilled: int
    demand_units: int
    fulfillment_bps: int | None
    min_fairness_bps: int | None
    bottleneck_entity_id: str | None
    bottleneck_device_type: str | None
    known_cost_cents: int
    units_with_unknown_cost: int
    cost_complete: bool
    shipments: int
    other_order: str


class SolveReport(FrozenModel):
    overall_status: OverallStatus
    optimality_proven: bool
    timed_out: bool
    stages: tuple[StageOutcome, ...]
    total_deterministic_time: float
    total_wall_time_seconds: float = Field(default=0.0, exclude=True)
    limits: SolveLimits
    limitations: tuple[str, ...]
    tradeoffs: TradeOffs | None = None
