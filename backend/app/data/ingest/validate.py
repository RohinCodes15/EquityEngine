"""Validation of normalized inventory records against their manifests (exit nonzero on error)."""

from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .common import MANIFEST_DIR, NORMALIZED_DIR

REQUIRED_FIELDS = ("source_id", "description", "quantity", "source_url", "raw_sha256", "item_date")
DEDUP_KEY = ("source_id", "description", "location", "quantity", "raw_locator")
TARGET_RECORDS = 100
MIN_CATEGORIES = 5


@dataclass(frozen=True)
class ValidationReport:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict[str, object]:
        return {"ok": self.ok, "errors": list(self.errors), "warnings": list(self.warnings)}


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _missing(row: Mapping[str, object], name: str) -> bool:
    value = row.get(name)
    return value is None or (isinstance(value, str) and not value.strip())


def _duplicates(values: Sequence[object]) -> list[object]:
    return [v for v, n in Counter(values).items() if n > 1]


def validate(
    records: Sequence[Mapping[str, object]],
    manifests: Sequence[Mapping[str, object]],
    target: int = TARGET_RECORDS,
    min_categories: int = MIN_CATEGORIES,
) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    for dup in _duplicates([r.get("record_id") for r in records]):
        errors.append(f"duplicate record_id: {dup}")
    keys = [tuple(r.get(k) for k in DEDUP_KEY) for r in records]
    for dup in _duplicates(keys):
        errors.append(f"duplicate (source_id, description, location, quantity, raw_locator): {dup}")
    for index, row in enumerate(records):
        for name in REQUIRED_FIELDS:
            if _missing(row, name):
                errors.append(f"record {row.get('record_id', index)}: missing {name}")
        if not _missing(row, "quantity") and not _is_positive_int(row.get("quantity")):
            errors.append(f"record {row.get('record_id', index)}: quantity must be integer > 0")
    counts = Counter(str(r.get("source_id")) for r in records)
    manifest_ids = {str(m.get("source_id")) for m in manifests}
    for source_id in sorted(set(counts) - manifest_ids):
        errors.append(f"records for {source_id} have no manifest")
    for manifest in manifests:
        source_id = str(manifest.get("source_id"))
        expected = manifest.get("rows_included")
        if counts.get(source_id, 0) != expected:
            errors.append(
                f"{source_id}: {counts.get(source_id, 0)} records but manifest rows_included={expected}"
            )
    categories = {r.get("category") for r in records if r.get("category")}
    if len(categories) < min_categories:
        errors.append(f"only {len(categories)} categories present (need >= {min_categories})")
    if len(records) < target:
        warnings.append(
            f"TARGET SHORTFALL: {len(records)} records included, target is {target}"
        )
    return ValidationReport(tuple(errors), tuple(warnings))


NON_SOURCE_MANIFESTS = frozenset({"summary.json", "compatibility.json"})
INVENTORY_DATASET = "inventory"


def load_manifests(dataset: str) -> list[dict[str, object]]:
    """Source manifests for one dataset ('inventory', 'schools' or 'demand').

    Manifests written before the schools/demand datasets existed have no 'dataset' key and
    count as inventory.
    """
    loaded = [
        json.loads(p.read_text())
        for p in sorted(MANIFEST_DIR.glob("*.json"))
        if p.name not in NON_SOURCE_MANIFESTS
    ]
    return [m for m in loaded if m.get("dataset", INVENTORY_DATASET) == dataset]


def load_outputs() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    path = NORMALIZED_DIR / "inventory.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return records, load_manifests(INVENTORY_DATASET)


def main() -> int:
    records, manifests = load_outputs()
    report = validate(records, manifests)
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    print("validation:", "PASS" if report.ok else "FAIL")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
