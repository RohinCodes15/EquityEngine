"""Deterministic writers for normalized outputs and manifests."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from .build import SourceResult
from .common import MANIFEST_DIR, NORMALIZED_DIR
from .schema import ExcludedRecord, InventoryRecord

INVENTORY_FIELDS = tuple(InventoryRecord.model_fields)
EXCLUDED_FIELDS = tuple(ExcludedRecord.model_fields)


def sorted_records(results: tuple[SourceResult, ...]) -> tuple[InventoryRecord, ...]:
    rows = [r for result in results for r in result.records]
    return tuple(sorted(rows, key=lambda r: (r.source_id, r.raw_locator)))


def sorted_excluded(results: tuple[SourceResult, ...]) -> tuple[ExcludedRecord, ...]:
    rows = [r for result in results for r in result.excluded]
    return tuple(sorted(rows, key=lambda r: (r.source_id, r.raw_locator)))


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(results: tuple[SourceResult, ...]) -> None:
    NORMALIZED_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    records = [r.model_dump() for r in sorted_records(results)]
    excluded = [r.model_dump() for r in sorted_excluded(results)]
    _write_csv(NORMALIZED_DIR / "inventory.csv", INVENTORY_FIELDS, records)
    with (NORMALIZED_DIR / "inventory.jsonl").open("w", encoding="utf-8") as handle:
        for row in records:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    _write_csv(NORMALIZED_DIR / "excluded.csv", EXCLUDED_FIELDS, excluded)
    for result in results:
        text = json.dumps(result.manifest.model_dump(), indent=2, sort_keys=True)
        (MANIFEST_DIR / f"{result.manifest.source_id}.json").write_text(text + "\n")


def build_summary(results: tuple[SourceResult, ...], validation: dict[str, object]) -> dict[str, object]:
    records = sorted_records(results)
    by_source = {
        r.manifest.source_id: {
            "status": r.manifest.status,
            "rows_extracted": r.manifest.rows_extracted,
            "rows_included": r.manifest.rows_included,
            "rows_excluded": r.manifest.rows_excluded,
            "availability": dict(Counter(x.availability for x in r.records)),
            "categories": dict(sorted(Counter(x.category for x in r.records).items())),
        }
        for r in results
    }
    reasons = Counter(e.exclusion_reason.split(":")[0] for e in sorted_excluded(results))
    return {
        "total_included": len(records),
        "total_excluded": len(sorted_excluded(results)),
        "by_source": by_source,
        "by_category": dict(sorted(Counter(r.category for r in records).items())),
        "by_availability": dict(sorted(Counter(r.availability for r in records).items())),
        "exclusion_reasons": dict(sorted(reasons.items())),
        "validation": validation,
    }


def write_summary(summary: dict[str, object]) -> None:
    text = json.dumps(summary, indent=2, sort_keys=True)
    (MANIFEST_DIR / "summary.json").write_text(text + "\n")
