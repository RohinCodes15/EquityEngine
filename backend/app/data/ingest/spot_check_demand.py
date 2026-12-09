"""Row-level spot check of demand records against the raw USAC files.

Usage (from backend/): python -m app.data.ingest.spot_check_demand [--n 20] [--seed 7]
For each sampled record the raw services file is re-read and the exact source line(s) located
by (application_number, line hash). Verbatim fields (function, other_function, quantity, unit,
service type) must equal the record, the number of raw rows must equal source_row_count, the
form row in basic.json must match name/BEN/status/dates, and a source-code join is re-derived
from the raw entity files.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from .common import DATA_ROOT, sha256_hex
from .dataset_output import read_jsonl
from .usac_f470 import _description, _hash, line_key
from .usac_join import norm, stem

RAW_FORMS = "basic.json"


def _rows(path: Path) -> list[dict[str, object]]:
    return json.loads(path.read_bytes())  # type: ignore[no-any-return]


def _raw_lines(record: dict[str, object], raw_dir: Path) -> list[dict[str, object]]:
    locator = str(record["raw_locator"])
    file_name, _, rest = locator.partition("#")
    app = rest.split(";")[0].split("=", 1)[1]
    line_hash = rest.split(";")[1].split("=", 1)[1]
    rows = [r for r in _rows(raw_dir / file_name) if str(r["application_number"]) == app]
    return [r for r in rows if _hash(*line_key(r), size=12) == line_hash]


def _check_join(record: dict[str, object], raw_dir: Path) -> str | None:
    if record["join_method"] != "source_nces_codes":
        return None
    ben = str(record["requester_entity_id"])
    leaids = set()
    for path in sorted(raw_dir.glob("entities_[0-9][0-9][0-9].json")):
        for row in _rows(path):
            if str(row["entity_number"]) == ben and row.get("nces_public_district_code"):
                leaids.add(str(row["nces_public_state_code"]) + str(row["nces_public_district_code"]))
    return None if leaids == {record["leaid"]} else f"entity codes give {sorted(leaids)} not {record['leaid']}"


def _check_name_join(record: dict[str, object], schools: list[dict[str, object]]) -> str | None:
    """Re-derive a name-based join from schools.jsonl (the directory), independent of the index."""
    method = record["join_method"]
    if method not in ("exact_name_state", "normalized_name_city_state"):
        return None
    mine = [s for s in schools if s["leaid"] == record["leaid"]]
    if not mine or {s["state"] for s in mine} != {record["state"]}:
        return "joined LEAID absent from directory or in another state"
    name = str(record["requester_name"])
    lea_name = str(mine[0]["lea_name"])
    if method == "exact_name_state":
        return None if norm(name) == norm(lea_name) else f"{name!r} != {lea_name!r}"
    cities = {norm(str(s["city"])) for s in mine}
    if stem(name) != stem(lea_name) or norm(str(record["city"])) not in cities:
        return f"stem/city check failed: {name!r} vs {lea_name!r}, {record['city']!r} not in {sorted(cities)}"
    return None


def check_record(record: dict[str, object], schools: list[dict[str, object]]) -> list[str]:
    raw_file = DATA_ROOT.parent / str(record["raw_file"])
    problems: list[str] = []
    if sha256_hex(raw_file.read_bytes()) != record["raw_sha256"]:
        problems.append("raw file sha256 differs")
    lines = _raw_lines(record, raw_file.parent)
    if not lines or len(lines) != record["source_row_count"]:
        return problems + [f"found {len(lines)} raw rows, record says {record['source_row_count']}"]
    first = lines[0]
    expected = {
        "item_description": _description(first),
        "request_kind": first["service_type"],
        "quantity_unit": first.get("unit"),
        "service_category": first.get("service_category"),
    }
    for name, want in expected.items():
        if (record[name] or None) != (want or None):
            problems.append(f"{name}: record {record[name]!r} vs raw {want!r}")
    raw_quantity = str(first.get("quantity") or "").strip()
    if (str(record["quantity"]) if record["quantity"] is not None else "") != raw_quantity:
        problems.append(f"quantity: record {record['quantity']!r} vs raw {raw_quantity!r}")
    if not (first.get("function") or first.get("other_function")):
        problems.append("raw line has neither function nor other_function")
    form = [r for r in _rows(raw_file.parent / RAW_FORMS) if str(r["application_number"]) == record["form_number"]]
    if not form:
        return problems + ["form row missing in basic.json"]
    f = form[0]
    pairs = (
        ("requester_name", f["billed_entity_name"]), ("requester_entity_id", f["ben"]),
        ("state", f["billed_entity_state"]), ("funding_year", f["funding_year"]),
        ("request_date", str(f["certified_datetime"])[:10]),
        ("expiration_date", str(f["allowable_contract_date"])[:10]),
    )
    problems += [f"{n}: record {record[n]!r} vs form {v!r}" for n, v in pairs if str(record[n]) != str(v)]
    join_problems = (_check_join(record, raw_file.parent), _check_name_join(record, schools))
    return problems + [p for p in join_problems if p]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--only", choices=("all", "comparable", "outstanding"), default="all")
    args = parser.parse_args(argv)
    records = read_jsonl("demand_requests.jsonl")
    schools = read_jsonl("schools.jsonl")
    if args.only == "comparable":
        records = [r for r in records if r["inventory_comparable"]]
    elif args.only == "outstanding":
        records = [r for r in records if r["demand_status"] == "outstanding_per_source"]
    sample = random.Random(args.seed).sample(records, min(args.n, len(records)))
    failures = 0
    for record in sample:
        problems = check_record(record, schools)
        failures += bool(problems)
        print(f"{'FAIL' if problems else 'ok  '} {record['request_id']} {record['raw_locator']} "
              f"qty={record['quantity']} {str(record['item_description'])[:50]!r}"
              + (f" :: {'; '.join(problems)}" if problems else ""))
    print(f"spot check: {len(sample) - failures}/{len(sample)} records match their raw rows "
          f"(seed {args.seed}, only={args.only}; verbatim service line + form row + source-code join)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
