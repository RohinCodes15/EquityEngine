"""Frozen model for one normalized NCES school record (WA and OK, school year 2024-25)."""

from __future__ import annotations

from .schema import FrozenModel


class SchoolRecord(FrozenModel):
    ncessch: str
    school_name: str
    leaid: str
    lea_name: str
    state: str
    city: str | None
    zip: str | None
    street_location: str | None
    latitude: float | None
    longitude: float | None
    locale_code: str | None
    school_level: str | None
    school_type: str | None
    school_status: str | None
    lowest_grade_offered_raw: str | None
    highest_grade_offered_raw: str | None
    lowest_grade_offered: str | None
    highest_grade_offered: str | None
    enrollment: int | None
    enrollment_raw: str | None
    enrollment_flag: str | None
    free_or_reduced_price_lunch: int | None
    frpl_raw: str | None
    frpl_flag: str | None
    title_i_status: str | None
    charter: str | None
    magnet: str | None
    virtual: str | None
    nslp_status: str | None
    missing_in_files: str
    data_year: int
    school_year: str
    surplus_district: bool
    surplus_publisher: str | None
    source_url: str
    raw_file: str
    raw_sha256: str
    joined_file_sha256: str
    license_name: str
    citation: str
