"""Run every source module and regenerate data/normalized and data/manifests.

Runs the inventory sources, then the NCES school directory (WA and OK) and the E-Rate Form 470
demand dataset, validates all of them, and writes the compatibility report.

Usage (from backend/): python -m app.data.ingest.run_all [--offline]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable

from . import compatibility, eastmont, gsa_auctions, hilldale, nces_schools, olympia_sd, usac_f470
from .build import SourceResult
from .dataset_output import (
    demand_summary,
    read_jsonl,
    schools_summary,
    write_demand,
    write_manifests,
    write_schools,
)
from .output import build_summary, sorted_records, write_outputs, write_summary
from .validate import validate
from .validate_demand import validate_demand, validate_schools

SOURCES: tuple[Callable[[bool], SourceResult], ...] = (
    olympia_sd.ingest,
    hilldale.ingest,
    eastmont.ingest,
    gsa_auctions.ingest,
)


def run(offline: bool) -> tuple[SourceResult, ...]:
    return tuple(ingest(offline) for ingest in SOURCES)


def run_datasets(offline: bool) -> tuple[nces_schools.SchoolResult, usac_f470.DemandResult]:
    schools = nces_schools.ingest(offline)
    return schools, usac_f470.ingest(offline, schools.records)


def _run_datasets_and_validate(offline: bool) -> tuple[dict[str, object], bool]:
    schools, demand = run_datasets(offline)
    write_schools(schools.records)
    write_demand(demand.records, demand.excluded)
    write_manifests((*schools.manifests, demand.manifest))
    school_rows = [r.model_dump() for r in schools.records]
    demand_rows = [r.model_dump() for r in demand.records]
    errors = validate_schools(school_rows, [m.model_dump() for m in schools.manifests])
    report = validate_demand(
        demand_rows, school_rows, [demand.manifest.model_dump()], len(demand.excluded)
    )
    errors += list(report.errors)
    for message in (*report.warnings, *errors[:50]):
        print(("ERROR: " if message in errors else "WARNING: ") + message)
    print(f"schools={len(schools.records)} demand={len(demand.records)} "
          f"excluded={len(demand.excluded)} datasets validation:", "FAIL" if errors else "PASS")
    summary = {
        "schools": schools_summary(schools.records),
        "demand": demand_summary(demand.records, demand.excluded),
        "datasets_validation": {"ok": not errors, "errors": errors[:50]},
    }
    return summary, not errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="reuse data/raw instead of fetching")
    args = parser.parse_args(argv)
    results = run(args.offline)
    records = [r.model_dump() for r in sorted_records(results)]
    manifests = [r.manifest.model_dump() for r in results]
    report = validate(records, manifests)
    write_outputs(results)
    dataset_summary, datasets_ok = _run_datasets_and_validate(args.offline)
    write_summary({**build_summary(results, report.as_dict()), **dataset_summary})
    compatibility.write_report(
        compatibility.build_report(
            read_jsonl("inventory.jsonl"), read_jsonl("demand_requests.jsonl"),
            read_jsonl("schools.jsonl"),
        )
    )
    for r in results:
        m = r.manifest
        print(f"{m.source_id}: {m.status} extracted={m.rows_extracted} included={m.rows_included}"
              f" excluded={m.rows_excluded}" + (f" error={m.error}" if m.error else ""))
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    print("validation:", "PASS" if report.ok else "FAIL")
    return 0 if report.ok and datasets_ok else 1


if __name__ == "__main__":
    sys.exit(main())
