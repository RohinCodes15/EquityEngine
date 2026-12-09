"""Rule-based supply-demand matching over the normalized inventory and demand rows.

Pure functions over row mappings (as read from the normalized CSVs). Nothing is
mutated. A "match" is a compatible (supply row, demand row) pair, not an
allocation: one supply lot can appear in many pairs and the pairs are not
de-conflicted. Allocation belongs to the optimizer.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from .device_types import UNCLASSIFIED, brand_of, device_type

Row = Mapping[str, str]

# Same reference date the demand ingest used to decide "outstanding_per_source".
AS_OF = date(2026, 12, 9)

TIER_VERIFIED = "verified_current"
TIER_CANDIDATE = "candidate_current"
TIER_REPLAY = "historical_replay"

# Demand only exists for WA and OK, so only their neighbours are needed.
# Corner-only contact (Four Corners) does not count as bordering.
_BORDERS: Mapping[str, frozenset[str]] = {
    "WA": frozenset({"ID", "OR"}),
    "OK": frozenset({"AR", "CO", "KS", "MO", "NM", "TX"}),
}


@dataclass(frozen=True)
class MatchResult:
    pairs: tuple[dict[str, str], ...]
    rejections: Mapping[str, int]
    matched_record_ids: frozenset[str]
    matched_request_ids: frozenset[str]


def parse_iso_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def geo_tier(supply_state: str, demand_state: str) -> str:
    if not supply_state or not demand_state:
        return "unknown"
    if supply_state == demand_state:
        return "same_state"
    if demand_state in _BORDERS.get(supply_state, ()) or supply_state in _BORDERS.get(demand_state, ()):
        return "adjacent_state"
    return "distant"


def condition_status(condition_class: str) -> str:
    if condition_class in ("working", "fair"):
        return "usable_stated"
    if condition_class == "poor":
        return "unusable"
    return "usable_unverified"


def spec_status(demand_manufacturer: str, supply_description: str) -> str:
    text = demand_manufacturer.lower().strip()
    if not text:
        return "spec_unspecified"
    brand = brand_of(supply_description)
    if "no preference" in text or (brand is not None and brand in text):
        return "stated_compatible"
    if "or equivalent" in text:
        return "equivalence_unverified"
    return "brand_required_mismatch"


def _supply_state(inv: Row) -> str:
    state = inv.get("state", "").strip()
    if state:
        return state.upper()
    tail = inv.get("location", "").rsplit(",", 1)[-1].strip().upper()
    return tail if len(tail) == 2 else ""


def _positive_int(value: str) -> int | None:
    try:
        number = int(value)
    except ValueError:
        return None
    return number if number > 0 else None


def _is_current_supply(inv: Row) -> bool:
    end = parse_iso_date(inv.get("item_date", ""))
    return inv.get("availability") == "current" and end is not None and end >= AS_OF


def _is_current_demand(dem: Row) -> bool:
    end = parse_iso_date(dem.get("expiration_date", ""))
    return dem.get("demand_status") == "outstanding_per_source" and end is not None and end >= AS_OF


def evaluate_pair(inv: Row, dem: Row) -> tuple[str | None, dict[str, str]]:
    """Return (rejection_reason, pair). The pair is only meaningful when reason is None."""
    supply_type = device_type(inv["description"])
    demand_type = device_type(dem["item_description"])
    if UNCLASSIFIED in (supply_type, demand_type):
        return "device_type_unclassified", {}
    if supply_type != demand_type:
        return "device_type_mismatch", {}
    supply_qty = _positive_int(inv["quantity"])
    demand_qty = _positive_int(dem["quantity"])
    if supply_qty is None or demand_qty is None:
        return "quantity_invalid", {}
    condition = condition_status(inv.get("condition_class", ""))
    if condition == "unusable":
        return "supply_unusable", {}
    spec = spec_status(dem.get("manufacturer_text", ""), inv["description"])
    if spec == "brand_required_mismatch":
        return "spec_brand_required_mismatch", {}
    geography = geo_tier(_supply_state(inv), dem.get("state", "").upper())
    if geography in ("distant", "unknown"):
        return f"geo_{geography}", {}

    current = _is_current_supply(inv) and _is_current_demand(dem)
    if not current:
        tier = TIER_REPLAY
    elif condition == "usable_stated" and spec == "stated_compatible":
        tier = TIER_VERIFIED
    else:
        tier = TIER_CANDIDATE
    fill = min(supply_qty, demand_qty)
    flags = [
        flag
        for flag, applies in (
            ("condition_unverified", condition == "usable_unverified"),
            ("equivalence_unverified", spec == "equivalence_unverified"),
            ("spec_unspecified", spec == "spec_unspecified"),
            ("partial_fill", fill < demand_qty),
            ("adjacent_state_transport", geography == "adjacent_state"),
        )
        if applies
    ]
    return None, {
        "tier": tier,
        "record_id": inv["record_id"],
        "request_id": dem["request_id"],
        "device_type": supply_type,
        "supply_description": inv["description"],
        "supply_quantity": str(supply_qty),
        "demand_quantity": str(demand_qty),
        "fill_quantity": str(fill),
        "fill_ratio": f"{fill / demand_qty:.4f}",
        "supply_state": _supply_state(inv),
        "demand_state": dem.get("state", "").upper(),
        "geo_tier": geography,
        "condition_status": condition,
        "spec_status": spec,
        "demand_manufacturer": dem.get("manufacturer_text", ""),
        "supply_availability": inv.get("availability", ""),
        "supply_date": inv.get("item_date", ""),
        "demand_status": dem.get("demand_status", ""),
        "demand_contract_date": dem.get("expiration_date", ""),
        "flags": ";".join(flags),
        "supply_source_id": inv.get("source_id", ""),
        "supply_source_url": inv.get("source_url", ""),
        "demand_source_url": dem.get("source_url", ""),
    }


def match_all(inventory: Sequence[Row], demand: Sequence[Row]) -> MatchResult:
    pairs: list[dict[str, str]] = []
    rejections: Counter[str] = Counter()
    for inv in inventory:
        for dem in demand:
            reason, pair = evaluate_pair(inv, dem)
            if reason is None:
                pairs.append(pair)
            else:
                rejections[reason] += 1
    pairs.sort(key=lambda p: (p["tier"], p["request_id"], p["record_id"]))
    return MatchResult(
        pairs=tuple(pairs),
        rejections=dict(sorted(rejections.items())),
        matched_record_ids=frozenset(p["record_id"] for p in pairs),
        matched_request_ids=frozenset(p["request_id"] for p in pairs),
    )
