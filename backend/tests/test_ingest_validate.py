"""Tests for app.data.ingest.validate using small synthetic fixtures (no data/ files)."""

from collections.abc import Mapping

from app.data.ingest.validate import validate

CATEGORIES = ("computers_it", "furniture", "audio_visual", "science_shop_lab", "facility_kitchen_hvac")


def _record(n: int, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "record_id": f"id{n}",
        "source_id": "src_a",
        "description": f"item {n}",
        "location": "room",
        "quantity": 2,
        "raw_locator": f"row{n}",
        "source_url": "https://example.test/list",
        "raw_sha256": "abc",
        "item_date": "2026-01-01",
        "category": CATEGORIES[n % len(CATEGORIES)],
    }
    return {**base, **overrides}


def _manifest(included: int, source_id: str = "src_a") -> Mapping[str, object]:
    return {"source_id": source_id, "rows_included": included}


def _good_records(count: int = 5) -> list[dict[str, object]]:
    return [_record(n) for n in range(count)]


def test_passes_with_clean_data_and_warns_below_target() -> None:
    report = validate(_good_records(), [_manifest(5)])

    assert report.ok
    assert any("TARGET SHORTFALL" in w for w in report.warnings)


def test_no_shortfall_warning_when_target_met() -> None:
    report = validate(_good_records(5), [_manifest(5)], target=5)

    assert report.ok
    assert report.warnings == ()


def test_duplicate_record_id_is_an_error() -> None:
    records = [*_good_records(4), _record(9, record_id="id0")]

    report = validate(records, [_manifest(5)], target=1)

    assert any("duplicate record_id: id0" in e for e in report.errors)


def test_duplicate_content_key_is_an_error() -> None:
    twin = _record(1, record_id="other")
    records = [*_good_records(5), twin]

    report = validate(records, [_manifest(6)], target=1)

    assert any("duplicate (source_id" in e for e in report.errors)


def test_missing_required_field_is_an_error() -> None:
    records = [*_good_records(4), _record(4, raw_sha256=None, item_date="  ")]

    report = validate(records, [_manifest(5)], target=1)

    assert any("missing raw_sha256" in e for e in report.errors)
    assert any("missing item_date" in e for e in report.errors)


def test_quantity_must_be_positive_integer() -> None:
    bad = [_record(0, quantity=0), _record(1, quantity=2.5), _record(2, quantity=True)]

    report = validate([*bad, *_good_records(5)[3:]], [_manifest(5)], target=1)

    assert sum("quantity must be integer > 0" in e for e in report.errors) == 3


def test_manifest_count_mismatch_is_an_error() -> None:
    report = validate(_good_records(5), [_manifest(7)], target=1)

    assert any("manifest rows_included=7" in e for e in report.errors)


def test_records_without_manifest_is_an_error() -> None:
    report = validate(_good_records(5), [_manifest(5, source_id="other")], target=1)

    assert any("have no manifest" in e for e in report.errors)


def test_fewer_than_five_categories_is_an_error() -> None:
    records = [_record(n, category="furniture") for n in range(5)]

    report = validate(records, [_manifest(5)], target=1)

    assert any("only 1 categories" in e for e in report.errors)
