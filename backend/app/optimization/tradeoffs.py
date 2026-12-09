"""What the chosen priority bought, taken from the plan that was actually found."""

from app.optimization.models import BPS_SCALE, SolveConfig, preset_name
from app.optimization.results import Result
from app.optimization.solve_report import TradeOffs

OBJECTIVE_LABELS = {
    "fulfillment": "fulfillment (units served)",
    "cost": "cost (known cost in cents)",
    "fairness": "fairness (minimum group fairness in basis points)",
}
COMPARE_HINT = "Measure it with compare_presets (CLI --compare)."
GUARANTEE = "when both solves are OPTIMAL"


def _prioritized(result: Result, config: SolveConfig) -> str:
    if result.mode == "weighted":
        weights = result.weight_safeguard.weights_effective if result.weight_safeguard else None
        shown = weights or config.weights
        return (
            "one weighted sum of unmet units, known cost and fairness shortfall with weights "
            f"fulfillment={shown.fulfillment}, cost={shown.cost}, fairness={shown.fairness}"
        )
    order = ", then ".join(OBJECTIVE_LABELS[name] for name in config.priority)
    return f"{order}; each stage is optimised only among plans that keep the earlier ones optimal"


def _other_order(result: Result, config: SolveConfig, units: int) -> str:
    if result.mode == "weighted":
        return (
            "Weighted mode has no strict priority order: the weights set the exchange rate "
            "between units, cents and basis points. " + COMPARE_HINT
        )
    name = preset_name(config.priority)
    if name == "fulfillment_first":
        return (
            "fairness_first would maximise minimum group fairness first (this plan: "
            f"{result.min_fairness_bps} bps). Its minimum fairness is at least as high and its "
            f"units served at most as high as here ({units}) {GUARANTEE}; cost and shipments can "
            f"go either way. {COMPARE_HINT}"
        )
    if name == "fairness_first":
        return (
            f"fulfillment_first would maximise units served first (this plan: {units}). It serves "
            "at least as many units and its minimum fairness is at most as high as here "
            f"({result.min_fairness_bps} bps) {GUARANTEE}; cost and shipments can go either way. "
            f"{COMPARE_HINT}"
        )
    return f"This priority order is not a preset. {COMPARE_HINT}"


def build_tradeoffs(result: Result, config: SolveConfig) -> TradeOffs | None:
    """None when no plan exists (infeasible, unknown or budget not evaluable)."""
    if result.costs is None:
        return None
    units = result.units_transferred + result.units_purchased
    demand = result.total_demand_units
    bottleneck = result.bottleneck_group
    staged = result.mode == "staged"
    return TradeOffs(
        priority=config.priority if staged else None,
        preset=preset_name(config.priority) if staged else None,
        prioritized=_prioritized(result, config),
        units_fulfilled=units,
        demand_units=demand,
        fulfillment_bps=BPS_SCALE * units // demand if demand else None,
        min_fairness_bps=result.min_fairness_bps,
        bottleneck_entity_id=bottleneck.entity_id if bottleneck else None,
        bottleneck_device_type=bottleneck.device_type if bottleneck else None,
        known_cost_cents=result.costs.known_cost_cents,
        units_with_unknown_cost=result.costs.units_with_unknown_cost,
        cost_complete=result.costs.cost_complete,
        shipments=sum(1 for d in result.decisions if d.kind == "transfer"),
        other_order=_other_order(result, config, units),
    )
