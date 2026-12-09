"""Human-readable warnings attached to a result."""

from collections import Counter

from app.optimization.explain import Explanation
from app.optimization.models import SolveConfig
from app.optimization.prepare import Prepared

MANY_SHIPMENTS_PER_LOT = 5
REPLAY_WARNING = (
    "COUNTERFACTUAL: past requests are replayed against current supply. These are not current "
    "opportunities and must not be mixed with current results."
)
UNVERIFIED_FLAGS = {
    "condition_unverified": "condition of the supply is not verified",
    "equivalence_unverified": "the requester has not accepted the supply as equivalent",
}


def _unknown_cost_warning(prep: Prepared, explanation: Explanation) -> list[str]:
    if not prep.any_unknown_cost:
        return []
    lots = sorted({p.lot_id for p in prep.unknown_cost_pairs})
    offers = sorted(o.offer_id for o in prep.unknown_cost_offers)
    count = len(prep.unknown_cost_pairs) + len(offers)
    message = (
        f"{count} transfer/purchase option(s) in play have unknown cost (lots: {lots}, "
        f"offers: {offers}); unknown cost is never treated as 0. The cost stage is skipped, "
        "known_cost_cents covers only decisions with a known cost, and "
        f"{explanation.costs.units_with_unknown_cost} planned unit(s) have unknown cost."
    )
    return [message]


def _weighted_warnings(
    prep: Prepared, config: SolveConfig, max_unit_cost: int | None, cost_term_included: bool
) -> list[str]:
    w = config.weights
    exchange = (
        "Weights imply an exchange rate between units, cents and basis points "
        f"(w_fulfillment={w.fulfillment} per unmet unit, w_cost={w.cost} per cent, "
        f"w_fairness={w.fairness} per basis point). They are unit-less starting points and "
        "the result is only meaningful when w_fulfillment > max unit cost * w_cost."
    )
    notes = [exchange]
    if not cost_term_included and prep.any_unknown_cost:
        notes.append("Weighted cost term omitted: a cost in play is unknown.")
    if cost_term_included and max_unit_cost is not None and w.fulfillment <= max_unit_cost * w.cost:
        notes.append(
            f"Cost dominates: w_fulfillment ({w.fulfillment}) <= max unit cost ({max_unit_cost}) "
            f"* w_cost ({w.cost}), so the objective may prefer leaving demand unmet to shipping."
        )
    return notes


def _flag_warnings(explanation: Explanation) -> list[str]:
    units: Counter[str] = Counter()
    decisions: Counter[str] = Counter()
    for d in explanation.decisions:
        for flag in d.flags:
            if flag in UNVERIFIED_FLAGS:
                units[flag] += d.quantity
                decisions[flag] += 1
    return [
        f"{decisions[flag]} decision(s) ({units[flag]} units) carry {flag}: {UNVERIFIED_FLAGS[flag]}."
        for flag in sorted(units)
    ]


def build_warnings(
    prep: Prepared,
    config: SolveConfig,
    explanation: Explanation,
    max_unit_cost: int | None,
    cost_term_included: bool,
) -> tuple[str, ...]:
    notes = list(prep.warnings)
    if config.scenario == "historical_replay":
        notes.append(REPLAY_WARNING)
    notes += _unknown_cost_warning(prep, explanation)
    if config.mode == "weighted":
        notes += _weighted_warnings(prep, config, max_unit_cost, cost_term_included)
    notes += _flag_warnings(explanation)
    if sum(g.serviceable for g in prep.groups) >= 2 and explanation.units_unmet > 0:
        notes.append(
            "Allocations are whole units, so whole-unit rounding favours small requests when "
            "several requester entities compete for scarce supply."
        )
    shipments = Counter(d.lot_id for d in explanation.decisions if d.kind == "transfer")
    for lot_id, count in sorted(shipments.items()):
        if count >= MANY_SHIPMENTS_PER_LOT:
            notes.append(
                f"Lot {lot_id} is split into {count} shipments; no fixed shipping cost is "
                "modelled, so many tiny shipments are not penalised."
            )
    return tuple(notes)
