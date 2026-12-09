"""Metrics of an allocation, computed identically for every algorithm from validated charges.

A Charge is one decision resolved against the prepared problem: its entity and unit cost come
from the request and the source (lot pair or offer), never from the decision's own numbers.
Stored metrics are integers or exact Fractions; only the Jain index is a float (6 places).
"""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from app.optimization.models import BPS_SCALE
from app.optimization.prepare import Group, Prepared

PERCENT = 100
JAIN_DIGITS = 6
Number = int | Fraction | float | None


@dataclass(frozen=True)
class Charge:
    request_id: str
    entity_id: str
    kind: Literal["transfer", "purchase"]
    source_id: str
    quantity: int
    unit_cost_cents: int | None


@dataclass(frozen=True)
class Metrics:
    units_fulfilled: int
    total_demand_units: int
    fulfillment_bps: int | None
    min_fairness_bps: int | None
    min_group_pct_of_demand: Fraction | None  # percent over ALL groups, exact
    min_group_bps_of_demand: int | None  # same minimum, in basis points (floor)
    jain_index: float | None
    groups_with_zero_fulfillment: int
    number_of_shipments: int
    purchase_decisions: int
    units_transferred: int
    units_purchased: int
    inventory_unused_units: int
    transfer_cost_cents: int | None
    transfer_cost_complete: bool
    procurement_cost_cents: int | None
    procurement_cost_complete: bool
    units_with_unknown_cost: int
    cost_per_fulfilled_unit_cents: Fraction | None


def exact_json(value: Number) -> int | float | str | None:
    """int when integral, "p/q" otherwise; floats (Jain only), bools and None unchanged."""
    if value is None or isinstance(value, bool | float):
        return value
    fraction = Fraction(value)
    return (
        fraction.numerator
        if fraction.denominator == 1
        else f"{fraction.numerator}/{fraction.denominator}"
    )


def _jain(ratios: list[Fraction]) -> float | None:
    total = sum(ratios, Fraction(0))
    if not ratios or total == 0:
        return None
    squares = sum((r * r for r in ratios), Fraction(0))
    return round(float(total * total / (len(ratios) * squares)), JAIN_DIGITS)


def _fulfilled_by_group(prep: Prepared, charges: list[Charge]) -> dict[tuple[str, str], int]:
    received: dict[str, int] = {}
    for charge in charges:
        received[charge.request_id] = received.get(charge.request_id, 0) + charge.quantity
    return {g.key: sum(received.get(rid, 0) for rid in g.request_ids) for g in prep.groups}


def _kind_cost(charges: list[Charge], kind: str) -> tuple[int | None, bool]:
    """(sum of known costs, complete). None when decisions exist but none has a known cost;
    0 with complete True only when there is no decision of that kind."""
    of_kind = [c for c in charges if c.kind == kind]
    known = [c for c in of_kind if c.unit_cost_cents is not None]
    complete = len(known) == len(of_kind)
    if of_kind and not known:
        return None, False
    return sum(c.quantity * (c.unit_cost_cents or 0) for c in known), complete


def _group_metrics(
    groups: tuple[Group, ...], fulfilled: dict[tuple[str, str], int]
) -> tuple[int | None, Fraction | None, int | None, float | None, int]:
    serviceable = [g for g in groups if g.serviceable]
    min_fairness = (
        min(BPS_SCALE * fulfilled[g.key] // g.cap for g in serviceable) if serviceable else None
    )
    shares = [Fraction(PERCENT * fulfilled[g.key], g.demand) for g in groups]
    min_pct = min(shares) if shares else None
    min_bps = min(BPS_SCALE * fulfilled[g.key] // g.demand for g in groups) if groups else None
    jain = _jain([Fraction(fulfilled[g.key], g.cap) for g in serviceable])
    zero = sum(1 for g in serviceable if fulfilled[g.key] == 0)
    return min_fairness, min_pct, min_bps, jain, zero


def compute_metrics(prep: Prepared, charges: list[Charge]) -> Metrics:
    fulfilled = _fulfilled_by_group(prep, charges)
    units = sum(c.quantity for c in charges)
    demand = sum(r.quantity for r in prep.requests)
    min_fairness, min_pct, min_bps, jain, zero = _group_metrics(prep.groups, fulfilled)
    transfer_cost, transfer_complete = _kind_cost(charges, "transfer")
    procurement_cost, procurement_complete = _kind_cost(charges, "purchase")
    per_unit = (
        Fraction((transfer_cost or 0) + (procurement_cost or 0), units)
        if transfer_complete and procurement_complete and units > 0
        else None
    )
    shipped = sum(c.quantity for c in charges if c.kind == "transfer")
    return Metrics(
        units_fulfilled=units,
        total_demand_units=demand,
        fulfillment_bps=BPS_SCALE * units // demand if demand else None,
        min_fairness_bps=min_fairness,
        min_group_pct_of_demand=min_pct,
        min_group_bps_of_demand=min_bps,
        jain_index=jain,
        groups_with_zero_fulfillment=zero,
        number_of_shipments=sum(1 for c in charges if c.kind == "transfer"),
        purchase_decisions=sum(1 for c in charges if c.kind == "purchase"),
        units_transferred=shipped,
        units_purchased=units - shipped,
        inventory_unused_units=sum(lot.quantity for lot in prep.lots) - shipped,
        transfer_cost_cents=transfer_cost,
        transfer_cost_complete=transfer_complete,
        procurement_cost_cents=procurement_cost,
        procurement_cost_complete=procurement_complete,
        units_with_unknown_cost=sum(c.quantity for c in charges if c.unit_cost_cents is None),
        cost_per_fulfilled_unit_cents=per_unit,
    )


METRIC_FIELDS: tuple[str, ...] = tuple(Metrics.__dataclass_fields__)


def metrics_json(metrics: Metrics) -> dict[str, object]:
    """Fields in declaration order; Fractions as int or "p/q"."""
    return {name: exact_json(getattr(metrics, name)) for name in METRIC_FIELDS}
