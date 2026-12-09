"""Run the matcher over data/normalized and write data/matching/*.

Usage (from backend/): python -m app.data.matching.run_matching
Deterministic: same inputs give byte-identical outputs.
"""

import csv
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from .device_types import device_type
from .match import AS_OF, TIER_CANDIDATE, TIER_REPLAY, TIER_VERIFIED, MatchResult, match_all

ROOT = Path(__file__).resolve().parents[4]
NORMALIZED = ROOT / "data" / "normalized"
OUT = ROOT / "data" / "matching"

Row = Mapping[str, str]


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_rows(path: Path, rows: Sequence[Row], fields: Sequence[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def units_by_type(rows: Sequence[Row], description_key: str) -> dict[str, dict[str, int]]:
    records: Counter[str] = Counter()
    units: Counter[str] = Counter()
    for row in rows:
        kind = device_type(row[description_key])
        records[kind] += 1
        units[kind] += int(row["quantity"] or 0)
    return {k: {"records": records[k], "units": units[k]} for k in sorted(records)}


def tier_summary(result: MatchResult) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for tier in (TIER_VERIFIED, TIER_CANDIDATE, TIER_REPLAY):
        tier_pairs = [p for p in result.pairs if p["tier"] == tier]
        summary[tier] = {
            "pairs": len(tier_pairs),
            "distinct_supply_records": len({p["record_id"] for p in tier_pairs}),
            "distinct_demand_requests": len({p["request_id"] for p in tier_pairs}),
            "demand_units_in_pairs": sum(int(p["demand_quantity"]) for p in tier_pairs),
        }
    return summary


def relaxed_verified_count(result: MatchResult) -> int:
    """Current pairs that would be verified if an unverified 'used' condition were accepted."""
    return sum(
        1
        for p in result.pairs
        if p["tier"] in (TIER_VERIFIED, TIER_CANDIDATE) and p["spec_status"] == "stated_compatible"
    )


def main() -> None:
    inventory = read_rows(NORMALIZED / "inventory.csv")
    demand = read_rows(NORMALIZED / "demand_requests.csv")
    result = match_all(inventory, demand)
    OUT.mkdir(parents=True, exist_ok=True)
    pair_fields = list(result.pairs[0]) if result.pairs else ["tier"]
    write_rows(OUT / "matches.csv", result.pairs, pair_fields)
    unmatched_inventory = [r for r in inventory if r["record_id"] not in result.matched_record_ids]
    unmatched_demand = [r for r in demand if r["request_id"] not in result.matched_request_ids]
    write_rows(OUT / "unmatched_inventory.csv", unmatched_inventory,
               ["record_id", "source_id", "category", "description", "quantity", "condition", "availability", "state", "location"])
    write_rows(OUT / "unmatched_demand.csv", unmatched_demand,
               ["request_id", "item_description", "quantity", "state", "demand_status", "manufacturer_text", "requester_name"])
    summary = {
        "as_of": AS_OF.isoformat(),
        "inventory_records": len(inventory),
        "inventory_units": sum(int(r["quantity"]) for r in inventory),
        "demand_requests": len(demand),
        "demand_units": sum(int(r["quantity"]) for r in demand),
        "inventory_by_device_type": units_by_type(inventory, "description"),
        "demand_by_device_type": units_by_type(demand, "item_description"),
        "tiers": tier_summary(result),
        "relaxed_condition_verified_pairs": relaxed_verified_count(result),
        "rejections": result.rejections,
        "unmatched_inventory_records": len(unmatched_inventory),
        "unmatched_demand_requests": len(unmatched_demand),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
