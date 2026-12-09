"""Tests for the schools/demand ingest helpers using synthetic fixtures only (no data/ files)."""

from collections.abc import Mapping

from app.data.ingest.compatibility import category_overlap
from app.data.ingest.demand_classify import classify_line
from app.data.ingest.nces_parse import count_code, count_value, grade_value
from app.data.ingest.school_schema import SchoolRecord
from app.data.ingest.usac_f470 import parse_quantity
from app.data.ingest.usac_join import EntityCodes, build_index, join_entity, stem
from app.data.ingest.usac_status import derive_status
from app.data.ingest.validate_demand import null_counts, validate_demand, validate_schools

RETRIEVED = "2026-12-09T01:00:00Z"


def _school(ncessch: str, name: str, lea_name: str, city: str, state: str = "WA") -> SchoolRecord:
    return SchoolRecord(
        ncessch=ncessch, school_name=name, leaid=ncessch[:7], lea_name=lea_name, state=state,
        city=city, zip=None, street_location=None, latitude=None, longitude=None,
        locale_code=None, school_level=None, school_type=None, school_status="Open",
        lowest_grade_offered_raw=None, highest_grade_offered_raw=None, lowest_grade_offered=None,
        highest_grade_offered=None, enrollment=None, enrollment_raw=None, enrollment_flag=None,
        free_or_reduced_price_lunch=None, frpl_raw=None, frpl_flag=None, title_i_status=None,
        charter=None, magnet=None, virtual=None, nslp_status=None, missing_in_files="",
        data_year=2024, school_year="2024-2025", surplus_district=False, surplus_publisher=None,
        source_url="https://example.test/ccd", raw_file="data/raw/x.zip", raw_sha256="abc",
        joined_file_sha256="", license_name="PD", citation="cite",
    )


def _request(n: int, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "request_id": f"r{n}", "source_id": "src", "source_type": "e_rate_form_470",
        "request_kind": "Internal Connections", "item_description": "Switches",
        "category": "computers_it", "inventory_comparable": True, "quantity": 3,
        "unit_price": None, "total_price": None, "derived_total_price": None,
        "requester_name": "Alpha SD", "requester_type": "School District",
        "ncessch": None, "leaid": None, "join_method": "none", "state": "WA",
        "request_date": "2026-11-01", "expiration_date": "2026-11-29",
        "demand_status": "historical", "demand_evidence": "f470_status=Certified",
        "status_basis": "window ended", "source_url": "https://example.test",
        "raw_file": "data/raw/src/a.json", "raw_sha256": "sha", "raw_locator": f"a.json#{n}",
        "retrieved_at": RETRIEVED,
    }
    return {**base, **overrides}


_MANIFEST: Mapping[str, object] = {
    "source_id": "src", "rows_included": 1, "rows_excluded": 0,
    "parts": [{"raw_file": "data/raw/src/a.json", "sha256": "sha"}],
}
_SCHOOLS = [
    {"ncessch": "530001000001", "leaid": "5300010"},
    {"ncessch": "530001000002", "leaid": "5300010"},
]


def _errors(rows: list[dict[str, object]], manifest: Mapping[str, object] = _MANIFEST) -> list[str]:
    return list(validate_demand(rows, _SCHOOLS, [manifest], 0, target=1).errors)


def test_nces_negative_code_is_null_with_meaning() -> None:
    assert count_value("-9") is None and count_code("-9") == "not reported"
    assert count_value("212") == 212 and count_value("") is None
    assert grade_value("M") is None and grade_value("KG") == "KG"


def test_parse_quantity_keeps_only_positive_integers() -> None:
    assert parse_quantity("365") == (365, None)
    assert parse_quantity(None) == (None, None)
    assert parse_quantity("0")[0] is None and parse_quantity("0")[1] is not None
    assert parse_quantity("1.5")[1] is not None


def test_status_outstanding_only_when_window_open_and_certified() -> None:
    open_ = derive_status("Certified", "2026-12-20T00:00:00.000", "2026-11-22T10:00:00.000", RETRIEVED)
    old = derive_status("Certified", "2025-07-29T00:00:00.000", "2025-07-01T19:32:00.000", RETRIEVED)
    canceled = derive_status("Canceled", "2026-12-20T00:00:00.000", "2026-11-22", RETRIEVED)
    missing = derive_status("Certified", None, "2026-11-22", RETRIEVED)
    assert open_.status == "outstanding_per_source" and open_.expiration_date == "2026-12-20"
    assert old.status == "historical"
    assert canceled.status == "unverified" and missing.status == "unverified"


def test_classify_line_never_force_fits_services() -> None:
    assert classify_line("Internal Connections", "Switches", "Each") == ("computers_it", True)
    assert classify_line("Internal Connections", "Cabling", "Each") == ("other", False)
    assert classify_line("Basic Maintenance Of Internal Connections", "Switches", "Each")[1] is False
    assert classify_line("Internal Connections", "Switches", "Feet")[1] is False


def test_join_prefers_source_codes_and_requires_unique_exact_names() -> None:
    schools = [
        _school("530001000001", "Alpha HS", "Alpha School District", "Alpha"),
        _school("530002000001", "Beta HS", "Beta", "Beta City"),
        _school("530003000001", "Twin ES", "Twin", "X"),
        _school("530004000001", "Twin MS", "Twin", "Y"),
    ]
    index = build_index(schools)
    none = EntityCodes(None, None, None)
    by_code = join_entity(index, "School", "x", "x", "WA", EntityCodes("53", "00020", "00001"))
    assert (by_code.ncessch, by_code.method) == ("530002000001", "source_nces_codes")
    bad_code = join_entity(index, "School", "x", "x", "WA", EntityCodes("53", "99999", None))
    assert bad_code.method == "none" and "not found" in str(bad_code.note)
    exact = join_entity(index, "School District", "alpha school district", "z", "WA", none)
    assert (exact.leaid, exact.method) == ("5300010", "exact_name_state")
    stemmed = join_entity(index, "School District", "Beta School District 5", "Beta City", "WA", none)
    assert (stemmed.leaid, stemmed.confidence) == ("5300020", "normalized_unique_match")
    wrong_city = join_entity(index, "School District", "Beta School District 5", "Elsewhere", "WA", none)
    assert wrong_city.method == "none"
    ambiguous = join_entity(index, "School District", "Twin School District", "X", "WA", none)
    assert ambiguous.method == "none"
    other_state = join_entity(index, "School District", "Beta School District", "Beta City", "OK", none)
    assert other_state.method == "none"
    assert stem("Putnam City Independent School District 1") == "putnam city"


def test_validate_demand_accepts_clean_rows() -> None:
    assert _errors([_request(1)]) == []


def test_validate_demand_rejects_bad_rows() -> None:
    rows = [
        _request(1), _request(1),
        _request(2, quantity=0), _request(3, quantity=2.5), _request(4, unit_price="-1"),
        _request(5, item_description=""),
    ]
    text = " | ".join(_errors(rows, {**_MANIFEST, "rows_included": 6}))
    assert "duplicate request_id: r1" in text
    assert "quantity must be a positive integer" in text
    assert "unit_price must be >= 0" in text
    assert "missing item_description" in text


def test_outstanding_needs_evidence_and_open_window() -> None:
    open_ok = _request(1, demand_status="outstanding_per_source", expiration_date="2026-12-20")
    no_evidence = _request(2, demand_status="outstanding_per_source", demand_evidence="")
    closed = _request(3, demand_status="outstanding_per_source", expiration_date="2026-11-29")
    promoted = _request(4, demand_status="historical", expiration_date="2026-12-20")
    text = " | ".join(_errors([open_ok, no_evidence, closed, promoted], {**_MANIFEST, "rows_included": 4}))
    assert "request r1" not in text
    assert "r2: outstanding without evidence" in text
    assert "r3: outstanding but window end" in text
    assert "r4: historical but window end" in text


def test_ncessch_must_be_12_digits_exist_and_match_leaid() -> None:
    joined = _request(1, ncessch="530001000001", leaid="5300010", join_method="source_nces_codes")
    short = _request(2, ncessch="123", leaid="5300010", join_method="source_nces_codes")
    ghost = _request(3, ncessch="530009000001", leaid="5300090", join_method="source_nces_codes")
    text = " | ".join(_errors([joined, short, ghost], {**_MANIFEST, "rows_included": 3}))
    assert "r1" not in text
    assert "r2: ncessch not 12 digits" in text
    assert "r3: ncessch 530009000001 not in schools.csv" in text


def test_counts_and_hashes_must_match_manifest() -> None:
    text = " | ".join(_errors([_request(1, raw_sha256="other")], {**_MANIFEST, "rows_included": 2}))
    assert "records != manifest rows_included" in text
    assert "raw_sha256 differs from manifest part" in text


def test_validate_schools_flags_duplicates_and_bad_ids() -> None:
    good = {
        "ncessch": "530001000001", "leaid": "5300010", "school_name": "A", "lea_name": "L",
        "state": "WA", "data_year": 2024, "source_url": "u", "raw_sha256": "s",
        "license_name": "l", "citation": "c", "enrollment": 5,
        "free_or_reduced_price_lunch": None, "surplus_district": False,
    }
    manifest = {"source_id": "nces_ccd_directory_2425", "rows_included": 2}
    text = " | ".join(validate_schools([good, {**good, "enrollment": -9}], [manifest]))
    assert "duplicate ncessch" in text
    assert "enrollment must be a non-negative integer or null" in text
    assert "surplus LEAID 5306180 has no school" in text


def test_null_counts_counts_none_and_blank() -> None:
    assert null_counts([{"a": None, "b": ""}, {"a": 1, "b": " "}]) == {"a": 1, "b": 2}


def test_category_overlap_separates_comparable_and_outstanding() -> None:
    inventory = [{"category": "computers_it", "quantity": 10}]
    demand = [
        {"category": "computers_it", "quantity": 4, "inventory_comparable": True,
         "demand_status": "outstanding_per_source"},
        {"category": "other", "quantity": 99, "inventory_comparable": False,
         "demand_status": "historical"},
    ]
    result = category_overlap(inventory, demand)
    assert result["computers_it"]["demand_comparable_outstanding"] == {"records": 1, "units": 4}  # type: ignore[index]
    assert result["other"]["demand_comparable"] == {"records": 0, "units": 0}  # type: ignore[index]


def test_line_exclusion_keeps_only_whole_unit_equipment_with_stated_quantity() -> None:
    from app.data.ingest.usac_f470 import _line_exclusion

    base = {"service_type": "Internal Connections", "unit": "Each", "function": "Switches"}
    assert _line_exclusion(base, 3) is None
    assert _line_exclusion({**base, "service_type": "Basic Maintenance Of Internal Connections"}, 3)[0] == "not_equipment_service_type"  # type: ignore[index]
    assert _line_exclusion({**base, "service_type": "Data Transmission And/Or Internet Access"}, 3)[0] == "not_equipment_service_type"  # type: ignore[index]
    assert _line_exclusion({**base, "unit": "Feet"}, 300)[0] == "unit_not_each"  # type: ignore[index]
    assert _line_exclusion(base, None)[0] == "quantity_not_stated"  # type: ignore[index]
