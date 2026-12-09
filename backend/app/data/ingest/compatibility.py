"""Compatibility report: can surplus inventory be matched to documented demand?

Usage (from backend/): python -m app.data.ingest.compatibility
Reads data/normalized/{inventory,demand_requests,schools}.jsonl and writes
data/manifests/compatibility.json (deterministic; no new data is created, only counted).
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence

from .common import MANIFEST_DIR
from .dataset_output import read_jsonl
from .nces_parse import SURPLUS_LEAIDS

Row = Mapping[str, object]
NAME_TOKENS = {"5306180": "olympia", "5302310": "eastmont", "4014520": "hilldale"}


def _units(rows: Sequence[Row]) -> int:
    return sum(int(r["quantity"]) for r in rows if r.get("quantity") is not None)  # type: ignore[call-overload]


def _tally(rows: Sequence[Row]) -> dict[str, int]:
    return {"records": len(rows), "units": _units(rows)}


def _by(rows: Sequence[Row], key: str) -> dict[str, list[Row]]:
    grouped: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get(key))].append(row)
    return dict(sorted(grouped.items()))


def category_overlap(inventory: Sequence[Row], demand: Sequence[Row]) -> dict[str, object]:
    comparable = [r for r in demand if r["inventory_comparable"]]
    open_now = [r for r in comparable if r["demand_status"] == "outstanding_per_source"]
    inv, dem = _by(inventory, "category"), _by(demand, "category")
    cmp_, opn = _by(comparable, "category"), _by(open_now, "category")
    names = sorted(set(inv) | set(dem))
    return {
        name: {
            "inventory": _tally(inv.get(name, [])),
            "demand_all": _tally(dem.get(name, [])),
            "demand_comparable": _tally(cmp_.get(name, [])),
            "demand_comparable_outstanding": _tally(opn.get(name, [])),
        }
        for name in names
    }


def geography(inventory: Sequence[Row], demand: Sequence[Row]) -> dict[str, object]:
    comparable = [r for r in demand if r["inventory_comparable"]]
    inv_states = {k: _tally(v) for k, v in _by(inventory, "state").items()}
    dem_states = {k: _tally(v) for k, v in _by(comparable, "state").items()}
    leaid_rows = [r for r in comparable if r.get("leaid")]
    inv_leaids = {
        leaid: _tally([r for r in inventory if r["publisher"] == publisher])
        for leaid, publisher in SURPLUS_LEAIDS.items()
    }
    dem_leaids = {k: _tally(v) for k, v in _by(leaid_rows, "leaid").items()}
    return {
        "inventory_by_state": inv_states,
        "demand_comparable_by_state": dem_states,
        "states_with_both": sorted(set(inv_states) & set(dem_states)),
        "inventory_by_leaid_surplus_publishers": inv_leaids,
        "inventory_records_without_leaid": sum(
            1 for r in inventory if r["publisher"] not in SURPLUS_LEAIDS.values()
        ),
        "demand_comparable_with_leaid": len(leaid_rows),
        "demand_comparable_distinct_leaids": len(dem_leaids),
        "leaids_with_both": sorted(set(inv_leaids) & set(dem_leaids)),
    }


def surplus_districts(
    inventory: Sequence[Row], demand: Sequence[Row], schools: Sequence[Row]
) -> dict[str, object]:
    out: dict[str, object] = {}
    for leaid, publisher in SURPLUS_LEAIDS.items():
        inv = [r for r in inventory if r["publisher"] == publisher]
        joined = [r for r in demand if r.get("leaid") == leaid]
        token = NAME_TOKENS[leaid]
        mentions = [
            r for r in demand
            if token in str(r["requester_name"]).lower() and r.get("leaid") != leaid
        ]
        out[leaid] = {
            "publisher": publisher,
            "schools_in_directory": sum(1 for s in schools if s["leaid"] == leaid),
            "inventory_by_category": {k: _tally(v) for k, v in _by(inv, "category").items()},
            "demand_joined_by_leaid": {
                "all": _tally(joined),
                "comparable": _tally([r for r in joined if r["inventory_comparable"]]),
                "outstanding_comparable": _tally(
                    [r for r in joined if r["inventory_comparable"]
                     and r["demand_status"] == "outstanding_per_source"]
                ),
                "by_category": {k: _tally(v) for k, v in _by(joined, "category").items()},
                "by_status": dict(Counter(str(r["demand_status"]) for r in joined)),
                "requester_names": sorted({str(r["requester_name"]) for r in joined}),
            },
            "name_mentions_not_joined": {
                "note": "requester name contains the district token but the record is NOT joined "
                "to this LEAID; descriptive only, not evidence of a match",
                "records": len(mentions),
                "requester_names": sorted({str(r["requester_name"]) for r in mentions}),
            },
        }
    return out


def field_gaps(inventory: Sequence[Row], demand: Sequence[Row]) -> dict[str, object]:
    comparable = [r for r in demand if r["inventory_comparable"]]
    n = len(demand)
    nulls = {f: sum(1 for r in demand if r.get(f) is None) for f in
             ("unit_price", "total_price", "quantity", "ncessch", "leaid", "expiration_date")}
    return {
        "demand_records": n,
        "demand_null_counts": nulls,
        "demand_comparable_with_ncessch": sum(1 for r in comparable if r.get("ncessch")),
        "demand_comparable_with_leaid": sum(1 for r in comparable if r.get("leaid")),
        "distinct_comparable_function_texts": len({str(r["item_description"]) for r in comparable}),
        "blocking_gaps": [
            "demand has no price (USAC Form 470 carries none); only quantity and a generic "
            "function such as 'Switches And Necessary Software And Licenses'",
            "demand has no make/model or condition requirement; inventory make_model is mostly "
            "null and condition_class is mostly 'unknown'",
            "comparable demand is E-Rate Category 2 network equipment (switches, access points, "
            "firewalls, routers); the keyword classifier maps it to computers_it, but surplus "
            "inventory computers_it is Chromebooks, phones and desktops, so units are not "
            "interchangeable without a finer item type",
            "inventory records carry only a publisher name (and free-text location); no ncessch or "
            "leaid, except through the three publisher-to-LEAID mappings; GSA lots have no LEAID",
            f"only {sum(1 for r in demand if r.get('ncessch'))} of {n} demand records join to an "
            "NCES school (district-level applicants dominate); "
            f"{sum(1 for r in demand if r.get('leaid'))} join to a LEAID by source codes or an "
            "exact unique name",
            "demand status is only the 28-day minimum bidding window: 'outstanding_per_source' "
            "means that window is not over, not that equipment is still needed",
        ],
    }


def unit_semantics(inventory: Sequence[Row], demand: Sequence[Row]) -> dict[str, object]:
    return {
        "inventory_quantity": "positive integer count of items per row",
        "demand_quantity": "positive integer from the source 'quantity' field, null when absent",
        "demand_units": dict(Counter(str(r.get("quantity_unit")) for r in demand).most_common()),
        "comparable_units": dict(
            Counter(str(r.get("quantity_unit")) for r in demand if r["inventory_comparable"])
        ),
        "price": "no unit or total price in either demand or inventory; per-unit vs total "
        "cannot be distinguished or compared",
        "aggregation": "a demand quantity is the total for one Form 470 service line, which may "
        "cover several entities of the billed district, not one school",
        "demand_lines_with_entities_served": sum(
            1 for r in demand if r.get("entities_served") is not None
        ),
        "inventory_rows": len(inventory),
        "whole_integers_only": all(
            isinstance(r.get("quantity"), int) for r in demand if r.get("quantity") is not None
        ),
    }


def build_report(inventory: Sequence[Row], demand: Sequence[Row], schools: Sequence[Row]) -> dict[str, object]:
    return {
        "category_overlap": category_overlap(inventory, demand),
        "geography": geography(inventory, demand),
        "surplus_district_demand": surplus_districts(inventory, demand, schools),
        "field_gaps": field_gaps(inventory, demand),
        "unit_semantics": unit_semantics(inventory, demand),
    }


def write_report(report: Mapping[str, object]) -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
    (MANIFEST_DIR / "compatibility.json").write_text(text + "\n")


def main() -> int:
    report = build_report(
        read_jsonl("inventory.jsonl"), read_jsonl("demand_requests.jsonl"), read_jsonl("schools.jsonl")
    )
    write_report(report)
    print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
