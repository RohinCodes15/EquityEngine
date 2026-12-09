"""Frozen, validated inputs for the allocation engine.

Quantities are whole units and money is whole cents (CP-SAT works on integers). A cost of
``None`` means unknown; it is never replaced by a default number anywhere in the engine.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_QUANTITY = 1_000_000
MAX_UNIT_COST_CENTS = 100_000_000
MAX_BUDGET_CENTS = 1_000_000_000_000_000
MAX_WEIGHT = 1_000_000
BPS_SCALE = 10_000

Tier = Literal["verified_current", "candidate_current", "historical_replay"]
GeoTier = Literal["same_state", "adjacent_state"]
Scenario = Literal["current", "historical_replay"]
SolveMode = Literal["staged", "weighted"]
Objective = Literal["fairness", "fulfillment", "cost"]
PriorityPreset = Literal["fulfillment_first", "fairness_first"]

TIER_RANK: dict[Tier, int] = {"verified_current": 0, "candidate_current": 1, "historical_replay": 2}
GEO_RANK: dict[GeoTier, int] = {"same_state": 0, "adjacent_state": 1}
SCENARIO_TIERS: dict[Scenario, frozenset[Tier]] = {
    "current": frozenset({"verified_current", "candidate_current"}),
    "historical_replay": frozenset({"historical_replay"}),
}
# Named staged priority orders. fulfillment_first is the default; fairness_first was the default
# before and is kept as a named alternative. In the stored benchmark reports, "engine_default"
# is fairness_first and "engine_fulfillment_first" is fulfillment_first.
PRIORITY_PRESETS: Mapping[PriorityPreset, tuple[Objective, ...]] = MappingProxyType(
    {
        "fulfillment_first": ("fulfillment", "cost", "fairness"),
        "fairness_first": ("fairness", "fulfillment", "cost"),
    }
)
DEFAULT_PRESET: PriorityPreset = "fulfillment_first"
DEFAULT_PRIORITY: tuple[Objective, ...] = PRIORITY_PRESETS[DEFAULT_PRESET]
OBJECTIVES: frozenset[Objective] = frozenset({"fairness", "fulfillment", "cost"})
MAX_SOLVE_SECONDS = 3600.0
DEFAULT_SOLVE_SECONDS = 10.0  # per CP-SAT solve, for both the deterministic and the wall limit

Quantity = Annotated[int, Field(ge=0, le=MAX_QUANTITY)]
UnitCostCents = Annotated[int, Field(ge=0, le=MAX_UNIT_COST_CENTS)]
BudgetCents = Annotated[int, Field(ge=0, le=MAX_BUDGET_CENTS)]
Identifier = Annotated[str, Field(min_length=1)]


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SupplyLot(FrozenModel):
    lot_id: Identifier
    device_type: Identifier
    quantity: Quantity


class DemandRequest(FrozenModel):
    """Demand from a requester entity (E-Rate applicants are mostly districts, not schools)."""

    request_id: Identifier
    entity_id: Identifier
    device_type: Identifier
    quantity: Quantity


class SupplierOffer(FrozenModel):
    offer_id: Identifier
    device_type: Identifier
    capacity: Quantity
    unit_price_cents: UnitCostCents | None = None


class EligiblePair(FrozenModel):
    """A lot-request pair the matcher already judged eligible. Cost None means unknown."""

    lot_id: Identifier
    request_id: Identifier
    tier: Tier
    geo_tier: GeoTier = "same_state"
    flags: tuple[str, ...] = ()
    unit_cost_cents: UnitCostCents | None = None


class EntityBudget(FrozenModel):
    entity_id: Identifier
    budget_cents: BudgetCents


class Weights(FrozenModel):
    """Unit-less starting points. Units: fulfillment per unmet unit, cost per cent,
    fairness per basis point of shortfall from 10000."""

    fulfillment: int = Field(default=1, ge=0, le=MAX_WEIGHT)
    cost: int = Field(default=1, ge=0, le=MAX_WEIGHT)
    fairness: int = Field(default=1, ge=0, le=MAX_WEIGHT)

    @model_validator(mode="after")
    def _at_least_one_positive(self) -> Self:
        if self.fulfillment == self.cost == self.fairness == 0:
            raise ValueError("at least one weight must be positive")
        return self


def preset_name(priority: tuple[Objective, ...]) -> PriorityPreset | None:
    """The preset whose order equals ``priority``, or None for any other order."""
    for name, order in PRIORITY_PRESETS.items():
        if order == tuple(priority):
            return name
    return None


class SolveConfig(FrozenModel):
    """Solver settings. ``preset`` is a shortcut for ``priority``; giving both is allowed only
    when they agree. Each CP-SAT solve stops at ``max_deterministic_time`` (reproducible) or
    ``max_wall_seconds`` (machine dependent), whichever comes first."""

    scenario: Scenario = "current"
    mode: SolveMode = "staged"
    preset: PriorityPreset | None = None
    priority: tuple[Objective, ...] = DEFAULT_PRIORITY
    weights: Weights = Weights()
    auto_scale_weights: bool = True
    floor_bps: int | None = Field(default=None, ge=0, le=BPS_SCALE)
    max_deterministic_time: float = Field(default=DEFAULT_SOLVE_SECONDS, gt=0, le=MAX_SOLVE_SECONDS)
    max_wall_seconds: float = Field(default=DEFAULT_SOLVE_SECONDS, gt=0, le=MAX_SOLVE_SECONDS)
    random_seed: int = 1

    @model_validator(mode="before")
    @classmethod
    def _resolve_preset(cls, data: Any) -> Any:
        if not isinstance(data, dict) or data.get("preset") is None:
            return data
        chosen = PRIORITY_PRESETS.get(data["preset"])
        if chosen is None:  # unknown name: the field's Literal type reports it
            return data
        explicit = data.get("priority")
        if explicit is not None and tuple(explicit) != chosen:
            raise ValueError(
                f"priority {list(explicit)} conflicts with preset {data['preset']!r} "
                f"({list(chosen)}); give only one of them"
            )
        return {**data, "priority": chosen}

    @model_validator(mode="after")
    def _priority_is_permutation(self) -> Self:
        if frozenset(self.priority) != OBJECTIVES or len(self.priority) != len(OBJECTIVES):
            raise ValueError(f"priority must be a permutation of {sorted(OBJECTIVES)}")
        return self


def _duplicates(values: list[str]) -> list[str]:
    seen: set[str] = set()
    repeated: set[str] = set()
    for value in values:
        (repeated if value in seen else seen).add(value)
    return sorted(repeated)


class Problem(FrozenModel):
    """All inputs. Validated at the boundary; the engine trusts nothing that bypasses this."""

    lots: tuple[SupplyLot, ...] = ()
    requests: tuple[DemandRequest, ...] = ()
    offers: tuple[SupplierOffer, ...] = ()
    pairs: tuple[EligiblePair, ...] = ()
    global_budget_cents: BudgetCents | None = None
    entity_budgets: tuple[EntityBudget, ...] = ()

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        for label, ids in (
            ("lot_id", [lot.lot_id for lot in self.lots]),
            ("request_id", [r.request_id for r in self.requests]),
            ("offer_id", [o.offer_id for o in self.offers]),
            ("entity budget entity_id", [b.entity_id for b in self.entity_budgets]),
            ("pair (lot_id, request_id)", [f"{p.lot_id}|{p.request_id}" for p in self.pairs]),
        ):
            repeated = _duplicates(ids)
            if repeated:
                raise ValueError(f"duplicate {label}: {repeated}")
        lots = {lot.lot_id: lot for lot in self.lots}
        requests = {r.request_id: r for r in self.requests}
        for pair in self.pairs:
            if pair.lot_id not in lots:
                raise ValueError(f"pair references unknown lot_id {pair.lot_id!r}")
            if pair.request_id not in requests:
                raise ValueError(f"pair references unknown request_id {pair.request_id!r}")
            if lots[pair.lot_id].device_type != requests[pair.request_id].device_type:
                raise ValueError(
                    f"pair ({pair.lot_id}, {pair.request_id}) joins different device types"
                )
        entities = {r.entity_id for r in self.requests}
        for budget in self.entity_budgets:
            if budget.entity_id not in entities:
                raise ValueError(f"entity budget for unknown entity_id {budget.entity_id!r}")
        return self
