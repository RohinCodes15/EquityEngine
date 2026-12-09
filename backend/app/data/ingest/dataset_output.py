"""Deterministic writers for the schools and demand datasets, plus loaders for validation."""

from __future__ import annotations

import csv
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from .common import MANIFEST_DIR, NORMALIZED_DIR
from .dataset_schema import DatasetManifest
from .demand_schema import DemandExcluded, DemandRequest
from .school_schema import SchoolRecord

SCHOOL_FIELDS = tuple(SchoolRecord.model_fields)
DEMAND_FIELDS = tuple(DemandRequest.model_fields)
DEMAND_EXCLUDED_FIELDS = tuple(DemandExcluded.model_fields)


def _plain(row: Mapping[str, object]) -> dict[str, object]:
    """JSON/CSV-safe copy: Decimal becomes its exact string, everything else is unchanged."""
    return {k: (str(v) if v.__class__.__name__ == "Decimal" else v) for k, v in row.items()}


def _write_csv(path: Path, fields: tuple[str, ...], rows: Sequence[Mapping[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _write_jsonl(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def write_schools(schools: Sequence[SchoolRecord]) -> None:
    NORMALIZED_DIR.mkdir(parents=True, exist_ok=True)
    rows = [_plain(s.model_dump()) for s in sorted(schools, key=lambda s: s.ncessch)]
    _write_csv(NORMALIZED_DIR / "schools.csv", SCHOOL_FIELDS, rows)
    _write_jsonl(NORMALIZED_DIR / "schools.jsonl", rows)


def write_demand(requests: Sequence[DemandRequest], excluded: Sequence[DemandExcluded]) -> None:
    NORMALIZED_DIR.mkdir(parents=True, exist_ok=True)
    rows = [_plain(r.model_dump()) for r in sorted(requests, key=lambda r: (r.source_id, r.raw_locator))]
    out = [_plain(e.model_dump()) for e in sorted(excluded, key=lambda e: (e.source_id, e.exclusion_id))]
    _write_csv(NORMALIZED_DIR / "demand_requests.csv", DEMAND_FIELDS, rows)
    _write_jsonl(NORMALIZED_DIR / "demand_requests.jsonl", rows)
    _write_csv(NORMALIZED_DIR / "demand_excluded.csv", DEMAND_EXCLUDED_FIELDS, out)


def write_manifests(manifests: Sequence[DatasetManifest]) -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    for manifest in manifests:
        text = json.dumps(manifest.model_dump(), indent=2, sort_keys=True)
        (MANIFEST_DIR / f"{manifest.source_id}.json").write_text(text + "\n")


def read_jsonl(name: str) -> list[dict[str, object]]:
    path = NORMALIZED_DIR / name
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def schools_summary(schools: Sequence[SchoolRecord]) -> dict[str, object]:
    return {
        "total": len(schools),
        "by_state": dict(sorted(Counter(s.state for s in schools).items())),
        "by_school_status": dict(sorted(Counter(s.school_status or "null" for s in schools).items())),
        "surplus_district_schools": dict(
            sorted(Counter(s.surplus_publisher for s in schools if s.surplus_district).items())
        ),
        "data_year": sorted({s.data_year for s in schools}),
    }


def demand_summary(
    requests: Sequence[DemandRequest], excluded: Sequence[DemandExcluded]
) -> dict[str, object]:
    comparable = [r for r in requests if r.inventory_comparable]
    return {
        "total_included": len(requests),
        "total_excluded": len(excluded),
        "inventory_comparable": len(comparable),
        "by_status": dict(sorted(Counter(r.demand_status for r in requests).items())),
        "by_category": dict(sorted(Counter(r.category for r in requests).items())),
        "by_state": dict(sorted(Counter(r.state for r in requests).items())),
        "comparable_by_status": dict(sorted(Counter(r.demand_status for r in comparable).items())),
        "with_ncessch": sum(1 for r in requests if r.ncessch),
        "with_leaid": sum(1 for r in requests if r.leaid),
        "exclusion_reasons": dict(sorted(Counter(e.exclusion_reason for e in excluded).items())),
    }
