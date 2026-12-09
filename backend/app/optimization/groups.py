"""Fairness group report: fulfilment per (requester entity, device type) group."""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from app.optimization.models import BPS_SCALE
from app.optimization.prepare import Prepared
from app.optimization.results import GroupFairness, GroupKey

PERCENT = 100


@dataclass(frozen=True)
class GroupSummary:
    groups: tuple[GroupFairness, ...]
    min_fairness_bps: int | None
    bottleneck: GroupKey | None
    unserviceable: tuple[GroupKey, ...]


def summarize_groups(prep: Prepared, unmet_by_request: Mapping[str, int]) -> GroupSummary:
    """Recompute fulfilment per group from unmet quantities. Groups with cap 0 are reported as
    structurally unserviceable and never enter the minimum."""
    fulfilled = {
        g.key: g.demand - sum(unmet_by_request.get(rid, 0) for rid in g.request_ids)
        for g in prep.groups
    }
    serviceable = [g for g in prep.groups if g.serviceable]
    bottleneck_key: tuple[str, str] | None = None
    if serviceable:
        worst = min(serviceable, key=lambda g: (Fraction(fulfilled[g.key], g.cap), g.key))
        bottleneck_key = worst.key

    rows: list[GroupFairness] = []
    for g in prep.groups:
        done = fulfilled[g.key]
        rows.append(
            GroupFairness(
                entity_id=g.entity_id,
                device_type=g.device_type,
                demand_units=g.demand,
                fulfilled_units=done,
                unmet_units=g.demand - done,
                cap_units=g.cap,
                serviceable=g.serviceable,
                pct_of_demand=round(PERCENT * done / g.demand, 2),
                pct_of_cap=round(PERCENT * done / g.cap, 2) if g.serviceable else None,
                fairness_bps=BPS_SCALE * done // g.cap if g.serviceable else None,
                is_bottleneck=g.key == bottleneck_key,
            )
        )
    bottleneck_row = next((r for r in rows if r.is_bottleneck), None)
    return GroupSummary(
        groups=tuple(rows),
        min_fairness_bps=bottleneck_row.fairness_bps if bottleneck_row else None,
        bottleneck=(
            GroupKey(entity_id=bottleneck_row.entity_id, device_type=bottleneck_row.device_type)
            if bottleneck_row
            else None
        ),
        unserviceable=tuple(
            GroupKey(entity_id=g.entity_id, device_type=g.device_type)
            for g in prep.groups
            if not g.serviceable
        ),
    )
