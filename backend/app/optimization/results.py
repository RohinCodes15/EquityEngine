"""Frozen, JSON-serializable outputs of the allocation engine."""

from typing import Literal

from pydantic import Field

from app.optimization.models import FrozenModel, Objective, Scenario, SolveMode, Tier, Weights
from app.optimization.solve_report import SolveReport
from app.optimization.statuses import LimitHit, OverallStatus, StageStatus
from app.optimization.weight_safeguard import WeightSafeguard

UnmetCause = Literal[
    "no_eligible_option", "supply_exhausted", "budget_at_limit", "allocated_elsewhere"
]
DecisionKind = Literal["transfer", "purchase"]

CURRENT_LABEL = "CURRENT: verified_current and candidate_current pairs only"
ENTITY_LABEL = "entity_id is the requester entity (E-Rate applicant; mostly districts, not schools)"
REPLAY_LABEL = "HISTORICAL REPLAY (counterfactual): past requests replayed against current supply"


class StageReport(FrozenModel):
    """One solve. Wall time is info only and excluded from JSON so identical inputs give
    identical output files."""

    name: str
    status: StageStatus
    objective: int | None = None
    best_bound: float | None = None
    deterministic_time: float = 0.0
    wall_time_seconds: float = Field(default=0.0, exclude=True)
    skipped_reason: str | None = None
    limit_hit: LimitHit | None = None


class Decision(FrozenModel):
    kind: DecisionKind
    lot_id: str | None = None
    offer_id: str | None = None
    request_id: str
    entity_id: str
    device_type: str
    quantity: int
    unit_cost_cents: int | None = None
    cost_cents: int | None = None
    tier: Tier | None = None
    flags: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


class UnmetRequest(FrozenModel):
    request_id: str
    entity_id: str
    device_type: str
    quantity: int
    cause: UnmetCause


class GroupKey(FrozenModel):
    entity_id: str
    device_type: str


class GroupFairness(FrozenModel):
    """Fairness group g = (requester entity, device type)."""

    entity_id: str
    device_type: str
    demand_units: int
    fulfilled_units: int
    unmet_units: int
    cap_units: int
    serviceable: bool
    pct_of_demand: float
    pct_of_cap: float | None
    fairness_bps: int | None
    is_bottleneck: bool


class LotInventory(FrozenModel):
    lot_id: str
    device_type: str
    quantity: int
    shipped: int
    remaining: int


class OfferUsage(FrozenModel):
    offer_id: str
    device_type: str
    capacity: int
    purchased: int
    remaining: int


class CostSummary(FrozenModel):
    """known_cost_cents is the spend of chosen decisions with a known cost. It is a lower
    bound unless cost_complete is true. total_cost_cents is None when any cost is unknown."""

    known_cost_cents: int
    units_with_unknown_cost: int
    cost_complete: bool
    total_cost_cents: int | None
    cost_stage_ran: bool


class ZeroSlackConstraint(FrozenModel):
    family: str
    name: str
    detail: str


class InfeasibilityCore(FrozenModel):
    constraints: tuple[str, ...]
    families: tuple[str, ...]
    explanation: str


class BudgetCheck(FrozenModel):
    budgets_set: tuple[str, ...]
    offending_lots: tuple[str, ...]
    offending_offers: tuple[str, ...]
    offending_pair_count: int


class ObjectiveBreakdown(FrozenModel):
    """Weighted mode only. Terms are weight * quantity in the term's own unit."""

    fulfillment_term: int
    cost_term: int | None
    fairness_term: int
    total: int
    units: str = "fulfillment: unmet units; cost: cents; fairness: basis points below 10000"


class Result(FrozenModel):
    scenario: Scenario
    scenario_label: str
    mode: SolveMode
    priority: tuple[Objective, ...] | None
    weights: Weights | None
    floor_bps: int | None
    entity_label: str = ENTITY_LABEL
    status: OverallStatus
    stages: tuple[StageReport, ...] = ()
    decisions: tuple[Decision, ...] = ()
    unmet: tuple[UnmetRequest, ...] = ()
    groups: tuple[GroupFairness, ...] = ()
    unserviceable_groups: tuple[GroupKey, ...] = ()
    min_fairness_bps: int | None = None
    bottleneck_group: GroupKey | None = None
    lots: tuple[LotInventory, ...] = ()
    offers: tuple[OfferUsage, ...] = ()
    costs: CostSummary | None = None
    objective_breakdown: ObjectiveBreakdown | None = None
    zero_slack_constraints: tuple[ZeroSlackConstraint, ...] = ()
    total_demand_units: int = 0
    units_transferred: int = 0
    units_purchased: int = 0
    units_unmet: int = 0
    warnings: tuple[str, ...] = ()
    infeasibility_core: InfeasibilityCore | None = None
    budget_check: BudgetCheck | None = None
    weight_safeguard: WeightSafeguard | None = None
    solve_report: SolveReport | None = None

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)
