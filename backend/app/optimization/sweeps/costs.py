"""Total cost and savings, defined once and computed from validated decisions only.

total_cost_cents = transfer cost + procurement cost of the decisions actually used. It is None
(with a reason) when any used decision has an unknown unit cost; it is never 0 for "unknown".

savings_vs_all_purchase_cents = (units fulfilled, each valued at the cheapest known offer unit
price of its request's device type, ignoring offer capacity and budgets) - total_cost_cents.
It is None (with a reason) when the total cost is unknown or when a fulfilled request's device
type has no offer with a known price. Positive means cheaper than buying everything.

pairwise_savings (baseline total cost - method total cost) is never reported alone: it travels
with the units difference and is flagged not like-for-like when the units differ.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.optimization.baselines.metrics import Metrics
from app.optimization.prepare import Prepared
from app.optimization.results import Decision

NOT_LIKE_FOR_LIKE = "NOT like-for-like: the two methods fulfilled different numbers of units"
UNKNOWN_DECISION_COST = "a used decision has an unknown unit cost"


@dataclass(frozen=True)
class CostBlock:
    total_cost_cents: int | None
    total_cost_reason: str | None
    all_purchase_value_cents: int | None
    savings_vs_all_purchase_cents: int | None
    savings_reason: str | None


def total_cost_cents(metrics: Metrics) -> int | None:
    """Transfer + procurement cost; None when any used decision has an unknown cost."""
    if not (metrics.transfer_cost_complete and metrics.procurement_cost_complete):
        return None
    return (metrics.transfer_cost_cents or 0) + (metrics.procurement_cost_cents or 0)


def cheapest_offer_price_by_device(prep: Prepared) -> dict[str, int]:
    """Cheapest known offer unit price per device type (offers of any capacity)."""
    cheapest: dict[str, int] = {}
    for offer in prep.offers:
        price = offer.unit_price_cents
        if price is not None and price < cheapest.get(offer.device_type, price + 1):
            cheapest[offer.device_type] = price
    return cheapest


def all_purchase_value_cents(
    prep: Prepared, decisions: Sequence[Decision]
) -> tuple[int | None, str | None]:
    """Fulfilled units valued at the cheapest offer price of each request's device type."""
    received: Counter[str] = Counter()
    for d in decisions:
        received[d.request_id] += d.quantity
    prices = cheapest_offer_price_by_device(prep)
    devices = {r.request_id: r.device_type for r in prep.requests}
    total = 0
    for request_id in sorted(received):
        device = devices[request_id]
        if device not in prices:
            reason = f"no offer with a known price exists for device type {device!r}"
            return None, reason
        total += received[request_id] * prices[device]
    return total, None


def cost_block(prep: Prepared, decisions: Sequence[Decision], metrics: Metrics) -> CostBlock:
    total = total_cost_cents(metrics)
    value, value_reason = all_purchase_value_cents(prep, decisions)
    total_reason = None if total is not None else UNKNOWN_DECISION_COST
    savings: int | None
    savings_reason: str | None
    if total is None:
        savings, savings_reason = None, UNKNOWN_DECISION_COST
    elif value is None:
        savings, savings_reason = None, value_reason
    else:
        savings, savings_reason = value - total, None
    return CostBlock(total, total_reason, value, savings, savings_reason)


def pairwise_savings(
    method_total: int | None,
    baseline_total: int | None,
    method_units: int,
    baseline_units: int,
) -> dict[str, object]:
    """savings_vs_baseline = baseline total cost - method total cost, with the units difference."""
    savings = (
        None if method_total is None or baseline_total is None else baseline_total - method_total
    )
    return {
        "savings_vs_baseline_cents": savings,
        "units_difference": method_units - baseline_units,
        "like_for_like": method_units == baseline_units,
    }
