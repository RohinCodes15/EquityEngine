"""Build SchoolRecord rows for all WA and OK schools from the NCES CCD 2024-25 files."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .common import DATA_ROOT, RawFetch, acquire
from .dataset_schema import DatasetManifest
from .nces_files import DATA_YEAR, NCES_FILES, SCHOOL_YEAR, NcesFile, iter_state_rows
from .nces_parse import (
    SURPLUS_LEAIDS,
    count_value,
    float_value,
    grade_value,
    text_or_none,
)
from .school_schema import SchoolRecord

LICENSE_NAME = "US federal government work; IES permission-to-replicate statement (public domain)"
LICENSE_EVIDENCE = (
    "https://nces.ed.gov/help/ (served at https://nces.ed.gov/about/public-access-research): "
    "\"Unless stated otherwise, all information on the U.S. Department of Education's IES website "
    "at http://ies.ed.gov is in the public domain and may be reproduced, published, linked to, or "
    "otherwise used without IES' permission. ... The following citation should be used when "
    "referencing all IES products: U.S. Department of Education. Institute of Education Sciences.\""
)
CITATION = (
    "U.S. Department of Education. Institute of Education Sciences. National Center for "
    "Education Statistics. Common Core of Data (CCD), Public Elementary/Secondary School "
    "Universe Survey, 2024-25 (Directory v.1a, School Characteristics v.1a, Lunch Program "
    "Eligibility v.2a, Membership v.1a) and EDGE public school geocodes 2024-25. "
    "https://nces.ed.gov/ccd/files.asp"
)
LUNCH_TOTAL = ("Free and Reduced-price Lunch Table", "No Category Codes", "Education Unit Total")
MEMBERSHIP_TOTAL = "Education Unit Total"
EXTRA_KEYS = ("characteristics", "lunch", "membership", "geocode")
TERMS_NOTE = (
    "nces.ed.gov robots.txt has no rule covering /ccd/Data or /programs/edge/data for User-agent "
    "*. Site terms beyond the quoted IES permission statement were not separately reviewed. The "
    "Urban Institute Education Data Portal API was NOT used: educationdata.urban.org/robots.txt "
    "has 'Disallow: /api/'."
)


@dataclass(frozen=True)
class SchoolResult:
    manifests: tuple[DatasetManifest, ...]
    records: tuple[SchoolRecord, ...]


def _one_per_school(rows: list[dict[str, str]], what: str) -> dict[str, dict[str, str]]:
    counts = Counter(r["NCESSCH"] for r in rows)
    dupes = sorted(k for k, n in counts.items() if n > 1)
    if dupes:
        raise ValueError(f"{what}: more than one selected row for NCESSCH {dupes[:3]}")
    return {r["NCESSCH"]: r for r in rows}


def _raw_path(fetch: RawFetch) -> Path:
    assert fetch.raw_file is not None
    return DATA_ROOT.parent / fetch.raw_file


def _load(spec: NcesFile, fetch: RawFetch) -> list[dict[str, str]]:
    return list(iter_state_rows(_raw_path(fetch), spec))


def _record(
    base: dict[str, str],
    extra: dict[str, dict[str, dict[str, str]]],
    shas: dict[str, str],
    fetch: RawFetch,
    spec: NcesFile,
) -> SchoolRecord:
    key = base["NCESSCH"]
    chars = extra["characteristics"].get(key)
    lunch = extra["lunch"].get(key)
    member = extra["membership"].get(key)
    geo = extra["geocode"].get(key)
    missing = [k for k in EXTRA_KEYS if key not in extra[k]]
    leaid = base["LEAID"]
    return SchoolRecord(
        ncessch=key,
        school_name=base["SCH_NAME"],
        leaid=leaid,
        lea_name=base["LEA_NAME"],
        state=base["ST"],
        city=text_or_none(base["LCITY"]),
        zip=text_or_none(base["LZIP"]),
        street_location=text_or_none(base["LSTREET1"]),
        latitude=float_value(geo["LAT"]) if geo else None,
        longitude=float_value(geo["LON"]) if geo else None,
        locale_code=text_or_none(geo["LOCALE"]) if geo else None,
        school_level=text_or_none(base["LEVEL"]),
        school_type=text_or_none(base["SCH_TYPE_TEXT"]),
        school_status=text_or_none(base["SY_STATUS_TEXT"]),
        lowest_grade_offered_raw=text_or_none(base["GSLO"]),
        highest_grade_offered_raw=text_or_none(base["GSHI"]),
        lowest_grade_offered=grade_value(base["GSLO"]),
        highest_grade_offered=grade_value(base["GSHI"]),
        enrollment=count_value(member["STUDENT_COUNT"]) if member else None,
        enrollment_raw=member["STUDENT_COUNT"] if member else None,
        enrollment_flag=member["DMS_FLAG"] if member else None,
        free_or_reduced_price_lunch=count_value(lunch["STUDENT_COUNT"]) if lunch else None,
        frpl_raw=lunch["STUDENT_COUNT"] if lunch else None,
        frpl_flag=lunch["DMS_FLAG"] if lunch else None,
        title_i_status=None,  # not published in the 2024-25 CCD school files used here
        charter=text_or_none(base["CHARTER_TEXT"]),
        magnet=None,  # not published in the 2024-25 CCD school files used here
        virtual=text_or_none(chars["VIRTUAL_TEXT"]) if chars else None,
        nslp_status=text_or_none(chars["NSLP_STATUS_TEXT"]) if chars else None,
        missing_in_files=",".join(missing),
        data_year=DATA_YEAR,
        school_year=SCHOOL_YEAR,
        surplus_district=leaid in SURPLUS_LEAIDS,
        surplus_publisher=SURPLUS_LEAIDS.get(leaid),
        source_url=spec.url,
        raw_file=fetch.raw_file or "",
        raw_sha256=fetch.sha256 or "",
        joined_file_sha256=";".join(f"{k}={shas[k]}" for k in EXTRA_KEYS),
        license_name=LICENSE_NAME,
        citation=CITATION,
    )


def _manifest(
    spec: NcesFile, fetch: RawFetch, extracted: int, included: int, note: str
) -> DatasetManifest:
    return DatasetManifest(
        dataset="schools",
        source_id=spec.source_id,
        source_url=spec.url,
        retrieved_at=fetch.retrieved_at,
        http_status=fetch.http_status,
        content_type=fetch.content_type,
        bytes=fetch.size,
        sha256=fetch.sha256,
        robots_allowed=fetch.robots_allowed,
        robots_note=fetch.robots_note,
        terms_note=TERMS_NOTE,
        extraction_method=f"{spec.description}; WA and OK rows streamed from the zip member",
        rows_extracted=extracted,
        rows_included=included,
        rows_excluded=extracted - included,
        availability_basis=f"school year {SCHOOL_YEAR}; point-in-time national release",
        status="ok" if fetch.ok else "failed",
        error=fetch.error,
        notes=note,
        license_name=LICENSE_NAME,
        license_evidence=LICENSE_EVIDENCE,
        citation=CITATION,
    )


def ingest(offline: bool) -> SchoolResult:
    fetches = {s.key: acquire(s.source_id, s.url, s.filename, offline) for s in NCES_FILES}
    specs = {s.key: s for s in NCES_FILES}
    failed = [k for k, f in fetches.items() if not f.ok]
    if failed:
        manifests = tuple(_manifest(specs[k], fetches[k], 0, 0, "not ingested") for k in specs)
        return SchoolResult(manifests, ())
    shas = {k: f.sha256 or "" for k, f in fetches.items()}
    directory = _load(specs["directory"], fetches["directory"])
    extra_rows = {k: _load(specs[k], fetches[k]) for k in EXTRA_KEYS}
    lunch_rows = [
        r for r in extra_rows["lunch"]
        if (r["DATA_GROUP"], r["LUNCH_PROGRAM"], r["TOTAL_INDICATOR"]) == LUNCH_TOTAL
    ]
    member_rows = [r for r in extra_rows["membership"] if r["TOTAL_INDICATOR"] == MEMBERSHIP_TOTAL]
    extra = {
        "characteristics": _one_per_school(extra_rows["characteristics"], "characteristics"),
        "lunch": _one_per_school(lunch_rows, "lunch total"),
        "membership": _one_per_school(member_rows, "membership total"),
        "geocode": _one_per_school(extra_rows["geocode"], "geocode"),
    }
    base_keys = _one_per_school(directory, "directory")
    records = tuple(
        sorted(
            (_record(row, extra, shas, fetches["directory"], specs["directory"])
             for row in base_keys.values()),
            key=lambda r: r.ncessch,
        )
    )
    notes = {
        "directory": "all WA and OK rows kept (open, closed, new, future, inactive)",
        "characteristics": "shared_time, NSLP status, virtual; one row per school",
        "lunch": f"selected {' / '.join(LUNCH_TOTAL)}; blank counts left null with DMS flag kept",
        "membership": f"selected TOTAL_INDICATOR '{MEMBERSHIP_TOTAL}'; blank counts left null",
        "geocode": "headerless pipe-delimited TXT; header from the xlsx in the same zip",
    }
    used = {"directory": len(directory)} | {
        k: len(set(extra[k]) & set(base_keys)) for k in EXTRA_KEYS
    }
    manifests = tuple(
        _manifest(
            specs[k],
            fetches[k],
            len(extra_rows[k]) if k in extra_rows else len(directory),
            used[k],
            notes[k],
        )
        for k in specs
    )
    return SchoolResult(manifests, records)
