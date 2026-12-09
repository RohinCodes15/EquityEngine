"""Validation of the schools and demand datasets (exit nonzero on any error).

Usage (from backend/): python -m app.data.ingest.validate_demand
"""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence

from .common import NORMALIZED_DIR
from .dataset_output import read_jsonl
from .nces_parse import SURPLUS_LEAIDS
from .validate import ValidationReport, load_manifests

TARGET_REQUESTS = 500
STATUSES = ("historical", "outstanding_per_source", "unverified")
DEMAND_REQUIRED = (
    "request_id", "source_id", "source_type", "request_kind", "item_description", "category",
    "requester_name", "requester_type", "state", "request_date", "demand_status",
    "demand_evidence", "status_basis", "source_url", "raw_file", "raw_sha256", "raw_locator",
    "retrieved_at",
)
SCHOOL_REQUIRED = (
    "ncessch", "school_name", "leaid", "lea_name", "state", "data_year", "source_url",
    "raw_sha256", "license_name", "citation",
)
_NCESSCH = re.compile(r"^\d{12}$")
_LEAID = re.compile(r"^\d{7}$")


def _blank(row: Mapping[str, object], name: str) -> bool:
    value = row.get(name)
    return value is None or (isinstance(value, str) and not value.strip())


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _non_negative_number(value: object) -> bool:
    try:
        return float(str(value)) >= 0
    except ValueError:
        return False


def null_counts(rows: Sequence[Mapping[str, object]]) -> dict[str, int]:
    """Number of rows where each field is null or an empty string."""
    if not rows:
        return {}
    return {name: sum(1 for r in rows if _blank(r, name)) for name in rows[0]}


def validate_schools(
    schools: Sequence[Mapping[str, object]], manifests: Sequence[Mapping[str, object]]
) -> list[str]:
    errors: list[str] = []
    keys = Counter(str(s.get("ncessch")) for s in schools)
    errors += [f"duplicate ncessch: {k}" for k, n in keys.items() if n > 1]
    for s in schools:
        ident = s.get("ncessch")
        errors += [f"school {ident}: missing {n}" for n in SCHOOL_REQUIRED if _blank(s, n)]
        if not _NCESSCH.match(str(ident)):
            errors.append(f"school {ident}: ncessch is not 12 digits")
        if not _LEAID.match(str(s.get("leaid"))) or not str(ident).startswith(str(s.get("leaid"))):
            errors.append(f"school {ident}: leaid is not the 7-digit prefix of ncessch")
        for name in ("enrollment", "free_or_reduced_price_lunch"):
            value = s.get(name)
            if value is not None and not (isinstance(value, int) and value >= 0):
                errors.append(f"school {ident}: {name} must be a non-negative integer or null")
    if len({s.get("data_year") for s in schools}) > 1:
        errors.append("schools span more than one data_year")
    present = {str(s.get("leaid")) for s in schools}
    errors += [f"surplus LEAID {k} has no school in directory" for k in SURPLUS_LEAIDS if k not in present]
    for s in schools:
        if bool(s.get("surplus_district")) != (str(s.get("leaid")) in SURPLUS_LEAIDS):
            errors.append(f"school {s.get('ncessch')}: surplus_district flag inconsistent with LEAID")
    directory = [m for m in manifests if str(m.get("source_id")).startswith("nces_ccd_directory")]
    if len(directory) != 1 or directory[0].get("rows_included") != len(schools):
        errors.append("schools.csv row count does not equal directory manifest rows_included")
    return errors


def _check_status(row: Mapping[str, object]) -> list[str]:
    ident = row.get("request_id")
    status = row.get("demand_status")
    if status not in STATUSES:
        return [f"request {ident}: invalid demand_status {status}"]
    retrieved = str(row.get("retrieved_at"))[:10]
    expiry = None if _blank(row, "expiration_date") else str(row.get("expiration_date"))
    if status == "outstanding_per_source":
        if _blank(row, "demand_evidence") or _blank(row, "status_basis"):
            return [f"request {ident}: outstanding without evidence"]
        if expiry is None or expiry < retrieved:
            return [f"request {ident}: outstanding but window end {expiry} < retrieval {retrieved}"]
    if status == "historical" and expiry is not None and expiry >= retrieved:
        return [f"request {ident}: historical but window end {expiry} >= retrieval {retrieved}"]
    return []


def _check_request(row: Mapping[str, object], ncessch: set[str], leaids: set[str]) -> list[str]:
    ident = row.get("request_id")
    errors = [f"request {ident}: missing {n}" for n in DEMAND_REQUIRED if _blank(row, n)]
    if not _blank(row, "quantity") and not _is_positive_int(row.get("quantity")):
        errors.append(f"request {ident}: quantity must be a positive integer")
    for name in ("unit_price", "total_price", "derived_total_price"):
        if not _blank(row, name) and not _non_negative_number(row.get(name)):
            errors.append(f"request {ident}: {name} must be >= 0")
    school, lea = row.get("ncessch"), row.get("leaid")
    if school is not None:
        if not _NCESSCH.match(str(school)):
            errors.append(f"request {ident}: ncessch not 12 digits")
        elif str(school) not in ncessch:
            errors.append(f"request {ident}: ncessch {school} not in schools.csv")
        if str(lea) != str(school)[:7]:
            errors.append(f"request {ident}: leaid is not the prefix of ncessch")
    if lea is not None and str(lea) not in leaids:
        errors.append(f"request {ident}: leaid {lea} not in schools.csv")
    if (school is not None or lea is not None) == (row.get("join_method") == "none"):
        errors.append(f"request {ident}: join_method inconsistent with ncessch/leaid")
    return errors + _check_status(row)


def validate_demand(
    requests: Sequence[Mapping[str, object]],
    schools: Sequence[Mapping[str, object]],
    manifests: Sequence[Mapping[str, object]],
    excluded_count: int,
    target: int = TARGET_REQUESTS,
) -> ValidationReport:
    errors: list[str] = []
    ids = Counter(str(r.get("request_id")) for r in requests)
    errors += [f"duplicate request_id: {k}" for k, n in ids.items() if n > 1]
    ncessch = {str(s["ncessch"]) for s in schools}
    leaids = {str(s["leaid"]) for s in schools}
    for row in requests:
        errors += _check_request(row, ncessch, leaids)
    by_source = Counter(str(r.get("source_id")) for r in requests)
    known = {str(m.get("source_id")) for m in manifests}
    errors += [f"records for {s} have no manifest" for s in sorted(set(by_source) - known)]
    for manifest in manifests:
        source = str(manifest.get("source_id"))
        if by_source.get(source, 0) != manifest.get("rows_included"):
            errors.append(f"{source}: {by_source.get(source, 0)} records != manifest rows_included")
        shas = {str(p.get("raw_file")): p.get("sha256") for p in manifest.get("parts") or []}  # type: ignore[attr-defined]
        for row in requests:
            if row.get("source_id") == source and shas.get(str(row.get("raw_file"))) != row.get("raw_sha256"):
                errors.append(f"request {row.get('request_id')}: raw_sha256 differs from manifest part")
    if sum(int(m.get("rows_excluded") or 0) for m in manifests) != excluded_count:  # type: ignore[call-overload]
        errors.append("demand_excluded.csv row count != manifest rows_excluded")
    warnings = []
    if len(requests) < target:
        warnings.append(f"TARGET SHORTFALL: {len(requests)} requests, target {target}")
    return ValidationReport(tuple(errors), tuple(warnings))


def _excluded_count() -> int:
    with (NORMALIZED_DIR / "demand_excluded.csv").open(newline="", encoding="utf-8") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def main() -> int:
    schools = read_jsonl("schools.jsonl")
    requests = read_jsonl("demand_requests.jsonl")
    school_errors = validate_schools(schools, load_manifests("schools"))
    report = validate_demand(requests, schools, load_manifests("demand"), _excluded_count())
    errors = school_errors + list(report.errors)
    for label, rows in (("schools", schools), ("demand_requests", requests)):
        nulls = {k: v for k, v in null_counts(rows).items() if v}
        print(f"null counts {label} (of {len(rows)}): {nulls}")
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in errors[:50]:
        print(f"ERROR: {error}")
    print(f"validation (schools={len(schools)}, demand={len(requests)}):", "FAIL" if errors else "PASS")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
