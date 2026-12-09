"""Validated objective scaling for weighted mode.

Weighted mode adds three terms with unit-less weights: w_fulfillment per unmet unit, w_cost per
cent of known cost and w_fairness per basis point of shortfall from 10000. When the cost term is
active (every cost in play is known and w_cost > 0), serving one unit must be worth more than the
largest per-unit cost penalty, or the optimum can serve nothing:

    safe_min_w_fulfillment = w_cost * (largest known unit cost in play, in cents) + 1

Serving a unit gains w_fulfillment; its cost penalty is at most w_cost * max_cost. With the safe
minimum, the gain exceeds the penalty by at least 1, so a plan that serves 0 units while some
unit can be served is never optimal (adding one unit improves the objective).
"""

from pydantic import Field

from app.optimization.model_builder import ModelTooLargeError
from app.optimization.models import MAX_WEIGHT, FrozenModel, Weights
from app.optimization.prepare import Prepared

WEIGHT_UNITS = (
    "w_fulfillment: per unmet unit; w_cost: per cent of known cost; "
    "w_fairness: per basis point below 10000"
)
UNSAFE_PREFIX = "WEIGHTS_UNSAFE"
SCALED_PREFIX = "WEIGHTS_SCALED"
ZERO_ALLOCATION_PREFIX = "zero_allocation_guard"


class WeightScalingError(ModelTooLargeError):
    """The scaled fulfillment weight would exceed the allowed weight range."""


class WeightSafeguard(FrozenModel):
    cost_term_in_play: bool
    max_unit_cost_cents: int | None
    safe_min_w_fulfillment: int | None
    weights_requested: Weights
    weights_effective: Weights
    scaled: bool
    auto_scale_enabled: bool
    unsafe: bool = Field(description="effective weights are below the safe minimum")
    zero_allocation_guard: bool = False
    units: str = WEIGHT_UNITS


def _safe_minimum(requested: Weights, max_unit_cost_cents: int | None) -> int | None:
    if max_unit_cost_cents is None or requested.cost == 0:
        return None  # the cost term is omitted or has no weight: nothing to protect
    return requested.cost * max_unit_cost_cents + 1


def plan_weights(
    requested: Weights, auto_scale: bool, max_unit_cost_cents: int | None
) -> WeightSafeguard:
    """Decide the weights the solver uses. ``max_unit_cost_cents`` is None when the cost term is
    omitted (an unknown cost is in play, or no costed option exists)."""
    safe_min = _safe_minimum(requested, max_unit_cost_cents)
    below = safe_min is not None and requested.fulfillment < safe_min
    scaled = below and auto_scale
    effective = requested
    if scaled and safe_min is not None:
        if safe_min > MAX_WEIGHT:
            raise WeightScalingError(
                f"cannot scale w_fulfillment to the safe minimum {safe_min} (w_cost="
                f"{requested.cost} * largest unit cost {max_unit_cost_cents} cents + 1): it "
                f"exceeds the maximum weight {MAX_WEIGHT}; lower w_cost or set "
                "auto_scale_weights=false to keep the requested weights"
            )
        effective = Weights(fulfillment=safe_min, cost=requested.cost, fairness=requested.fairness)
    return WeightSafeguard(
        cost_term_in_play=safe_min is not None,
        max_unit_cost_cents=max_unit_cost_cents,
        safe_min_w_fulfillment=safe_min,
        weights_requested=requested,
        weights_effective=effective,
        scaled=scaled,
        auto_scale_enabled=auto_scale,
        unsafe=below and not auto_scale,
    )


def safeguard_warnings(guard: WeightSafeguard) -> tuple[str, ...]:
    requested, effective = guard.weights_requested, guard.weights_effective
    if guard.scaled:
        scaled = (
            f"{SCALED_PREFIX}: w_fulfillment raised from {requested.fulfillment} to "
            f"{effective.fulfillment} (safe minimum = w_cost {requested.cost} * largest unit cost "
            f"{guard.max_unit_cost_cents} cents + 1) because serving a unit must be worth more "
            "than its largest per-unit cost penalty; otherwise the optimum can serve nothing. "
            "Set auto_scale_weights=false to keep the requested weights."
        )
        return (scaled,)
    if guard.unsafe:
        unsafe = (
            f"{UNSAFE_PREFIX}: w_fulfillment {requested.fulfillment} is below the safe minimum "
            f"{guard.safe_min_w_fulfillment} (w_cost {requested.cost} * largest unit cost "
            f"{guard.max_unit_cost_cents} cents + 1) and auto_scale_weights is off, so these "
            "weights can imply that a unit is worth less than its cost and the optimum may serve "
            "fewer units, or none."
        )
        return (unsafe,)
    return ()


def has_servable_units(prep: Prepared) -> bool:
    """True when some demand has eligible supply or offer capacity (prepare drops empty rows)."""
    return any(group.serviceable for group in prep.groups)


def zero_allocation_warning(units_served: int, prep: Prepared) -> str | None:
    """Flag a weighted plan that serves nothing although supply and demand exist."""
    if units_served > 0 or not has_servable_units(prep):
        return None
    return (
        f"{ZERO_ALLOCATION_PREFIX}: this weighted plan serves 0 units although eligible supply "
        "or offer capacity and demand exist. Cause: the weights imply that each unit is worth "
        "less than its cost (w_fulfillment <= w_cost * unit cost). This is a weight artefact, not "
        "a finding that nothing should be served; raise w_fulfillment or use auto_scale_weights."
    )
