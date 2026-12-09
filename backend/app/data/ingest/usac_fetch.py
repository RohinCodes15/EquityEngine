"""Fetch the USAC Open Data (Socrata SODA) Form 470 datasets for WA and OK school applicants.

Every query has an explicit limit and returns only whitelisted columns, so no contact names,
emails or phone numbers are downloaded. Rows returned must stay below the limit (no silent
truncation). Each batch is its own raw file with its own fetch metadata.
"""

from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass

from .common import IngestError, RawFetch, acquire

SOURCE_ID = "usac_f470_wa_ok_fy2026_27"
HOST = "https://opendata.usac.org/resource"
BASIC_DATASET = "jp7a-89nd"
SERVICES_DATASET = "39tn-hjzv"
ENTITY_DATASET = "7i5i-83qf"
STATES = ("WA", "OK")
FUNDING_YEARS = ("2026", "2027")
ELIGIBLE_APPLICANT_TYPES = ("School", "School District")
BATCH_SIZE = 60
LIMIT = 50000

BASIC_COLUMNS = (
    "application_number", "f470_status", "funding_year", "allowable_contract_date",
    "certified_datetime", "f470_number", "ben", "billed_entity_name", "organization_type",
    "applicant_type", "billed_entity_city", "billed_entity_state", "billed_entity_zip",
    "latitude", "longitude", "number_of_eligible_entities",
)
SERVICES_COLUMNS = (
    "application_number", "funding_year", "service_category", "service_type", "function",
    "other_function", "entities", "quantity", "unit", "minimum_capacity", "maximum_capacity",
    "installation_initial_configuration", "maintenance_technical_support", "manufacturer",
    "other_manufacturer", "rfp_identifier", "rfp_documents", "rfp_upload_date", "form_version",
)
ENTITY_COLUMNS = (
    "entity_number", "entity_name", "entity_type", "physical_city", "physical_state",
    "physical_zipcode", "nces_public_state_code", "nces_public_district_code",
    "nces_public_building_code", "public_school_district", "public_school",
)
_STATE_LIST = ", ".join(f"'{s}'" for s in STATES)
_YEAR_LIST = ", ".join(f"'{y}'" for y in FUNDING_YEARS)
_FORM_FILTER = f"billed_entity_state in ({_STATE_LIST}) and funding_year in ({_YEAR_LIST})"


@dataclass(frozen=True)
class Part:
    name: str
    fetch: RawFetch
    rows: tuple[dict[str, object], ...]


def soda_url(dataset: str, query: str) -> str:
    return f"{HOST}/{dataset}.json?{urllib.parse.urlencode({'$query': query}, quote_via=urllib.parse.quote)}"


def _quoted_list(values: list[str]) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in values)


def _fetch_part(name: str, dataset: str, query: str, offline: bool) -> Part:
    url = soda_url(dataset, query)
    fetch = acquire(SOURCE_ID, url, f"{name}.json", offline, meta_name=f"{name}.fetch.json")
    if not fetch.ok or fetch.body is None:
        raise IngestError(f"{name}: {fetch.error}")
    rows = json.loads(fetch.body)
    if not isinstance(rows, list):
        raise IngestError(f"{name}: SODA response is not a JSON list: {str(rows)[:200]}")
    if len(rows) >= LIMIT:
        raise IngestError(f"{name}: {len(rows)} rows reached the query limit {LIMIT}")
    return Part(name, fetch, tuple(rows))


def counts_query() -> str:
    return (
        "select funding_year, billed_entity_state, f470_status, count(*) as n "
        f"where {_FORM_FILTER} group by funding_year, billed_entity_state, f470_status "
        f"order by funding_year, billed_entity_state, f470_status limit {LIMIT}"
    )


def basic_query() -> str:
    return (
        f"select {', '.join(BASIC_COLUMNS)} where {_FORM_FILTER} "
        f"order by application_number limit {LIMIT}"
    )


def services_query(applications: list[str]) -> str:
    return (
        f"select {', '.join(SERVICES_COLUMNS)} where application_number in "
        f"({_quoted_list(applications)}) order by application_number, service_type, function, "
        f"other_function, quantity, manufacturer, rfp_upload_date limit {LIMIT}"
    )


def entity_query(bens: list[str]) -> str:
    return (
        f"select {', '.join(ENTITY_COLUMNS)} where entity_number in ({_quoted_list(bens)}) "
        f"order by entity_number limit {LIMIT}"
    )


def _batches(values: list[str]) -> list[list[str]]:
    return [values[i : i + BATCH_SIZE] for i in range(0, len(values), BATCH_SIZE)]


def is_eligible_form(basic_row: dict[str, object]) -> bool:
    return (
        basic_row.get("f470_status") == "Certified"
        and basic_row.get("applicant_type") in ELIGIBLE_APPLICANT_TYPES
    )


@dataclass(frozen=True)
class UsacParts:
    counts: Part
    basic: Part
    services: tuple[Part, ...]
    entities: tuple[Part, ...]

    @property
    def all_parts(self) -> tuple[Part, ...]:
        return (self.counts, self.basic, *self.services, *self.entities)


def fetch_all(offline: bool) -> UsacParts:
    counts = _fetch_part("basic_counts", BASIC_DATASET, counts_query(), offline)
    basic = _fetch_part("basic", BASIC_DATASET, basic_query(), offline)
    expected = sum(int(str(r["n"])) for r in counts.rows)
    if expected != len(basic.rows):
        raise IngestError(f"basic rows {len(basic.rows)} != count(*) total {expected}")
    eligible = [r for r in basic.rows if is_eligible_form(r)]
    applications = sorted({str(r["application_number"]) for r in eligible})
    bens = sorted({str(r["ben"]) for r in eligible})
    services = tuple(
        _fetch_part(f"services_{i:03d}", SERVICES_DATASET, services_query(batch), offline)
        for i, batch in enumerate(_batches(applications), start=1)
    )
    entities = tuple(
        _fetch_part(f"entities_{i:03d}", ENTITY_DATASET, entity_query(batch), offline)
        for i, batch in enumerate(_batches(bens), start=1)
    )
    return UsacParts(counts, basic, services, entities)
