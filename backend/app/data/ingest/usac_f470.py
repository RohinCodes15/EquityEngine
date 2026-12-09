"""E-Rate FCC Form 470 requests (USAC Open Data) from WA and OK school and school-district applicants.

Include rule: a service line becomes a DemandRequest only if it is an equipment purchase
(service_type "Internal Connections"), counted in whole units (unit "Each") with a stated
positive integer quantity. Maintenance, internet/circuit, managed-service, Category One
equipment ("Category One Network Equipment" is a Data Transmission service type), per-foot
cabling and quantity-less lines go to DemandExcluded with an explicit reason, never inferred.

Each unique service line of a certified Form 470 becomes one DemandRequest. The USAC services
dataset repeats a line once per attached RFP document and per form version (Original/Current),
so lines identical on every content field are collapsed; source_row_count records how many raw
rows each record stands for. Form-level exclusions (canceled, non school/district applicant, no
service lines) and unusable quantities go to DemandExcluded.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from .common import DATA_ROOT, IngestError
from .dataset_schema import DatasetManifest, RawPart
from .demand_classify import EQUIPMENT_SERVICE_TYPES, EQUIPMENT_UNIT, classify_line
from .demand_schema import DemandExcluded, DemandRequest
from .school_schema import SchoolRecord
from .usac_fetch import (
    BASIC_DATASET,
    ENTITY_DATASET,
    HOST,
    SERVICES_DATASET,
    SOURCE_ID,
    Part,
    UsacParts,
    fetch_all,
    is_eligible_form,
)
from .usac_join import EntityCodes, JoinResult, build_index, join_entity
from .usac_status import derive_status

LICENSE_NAME = "Public Domain (USAC Open Data dataset license)"
LICENSE_EVIDENCE = (
    "https://opendata.usac.org/api/views/{39tn-hjzv,jp7a-89nd,7i5i-83qf}.json each state "
    "license={'name': 'Public Domain'}, licenseId=PUBLIC_DOMAIN, attribution='Universal Service "
    "Administrative Company', attributionLink='http://usac.org', provenance='official'."
)
CITATION = (
    "Universal Service Administrative Company (USAC), Open Data: E-Rate Open Competitive "
    "Bidding Basic Information and Services Requested (FCC Form 470), and E-Rate Supplemental "
    "Entity Information. https://opendata.usac.org (datasets jp7a-89nd, 39tn-hjzv, 7i5i-83qf). "
    "Public Domain."
)
TERMS_NOTE = (
    "opendata.usac.org robots.txt allows /resource/*.json (only browse/odata/login-type paths "
    "are disallowed; Crawl-delay 1 honored). Dataset license is stated in the dataset metadata "
    "('Public Domain'); the portal's separate terms-of-use page was not reviewed. Only "
    "whitelisted non-personal columns were requested: contact, authorized-person and "
    "created/certified/modified-by fields, emails and phone numbers are never downloaded."
)
LINE_FIELDS = (
    "service_category", "service_type", "function", "other_function", "entities", "quantity",
    "unit", "minimum_capacity", "maximum_capacity", "installation_initial_configuration",
    "maintenance_technical_support", "manufacturer", "other_manufacturer",
)
ENTITY_CODE_FIELDS = ("nces_public_state_code", "nces_public_district_code", "nces_public_building_code")


@dataclass(frozen=True)
class DemandResult:
    manifest: DatasetManifest
    records: tuple[DemandRequest, ...]
    excluded: tuple[DemandExcluded, ...]


def _hash(*parts: object, size: int = 16) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:size]


def line_key(row: dict[str, object]) -> tuple[str, ...]:
    return tuple(str(row.get(name) or "") for name in LINE_FIELDS)


def parse_quantity(raw: object) -> tuple[int | None, str | None]:
    """(value, problem). Missing quantity is (None, None); non-positive-integer is a problem."""
    if raw is None or str(raw).strip() == "":
        return None, None
    text = str(raw).strip()
    if text.isdigit() and int(text) > 0:
        return int(text), None
    return None, f"quantity not a positive integer: '{text}'"


def entity_codes(parts: tuple[Part, ...]) -> dict[str, EntityCodes]:
    seen: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for part in parts:
        for row in part.rows:
            for name in ENTITY_CODE_FIELDS:
                if row.get(name):
                    seen[str(row["entity_number"])][name].add(str(row[name]))
    out: dict[str, EntityCodes] = {}
    for ben, fields in seen.items():
        conflict = any(len(v) > 1 for v in fields.values())
        pick = {k: next(iter(v)) if len(v) == 1 else None for k, v in fields.items()}
        out[ben] = EntityCodes(
            pick.get("nces_public_state_code"), pick.get("nces_public_district_code"),
            pick.get("nces_public_building_code"), conflict,
        )
    return out


def unique_forms(rows: tuple[dict[str, object], ...]) -> list[dict[str, object]]:
    """One row per application: the basic dataset repeats forms once per version (Original and
    Current). Rows must agree on every field except the PDF link; the Current PDF is preferred."""
    by_app: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        by_app[str(row["application_number"])].append(row)
    forms: list[dict[str, object]] = []
    for app, versions in sorted(by_app.items()):
        for name in versions[0]:
            if name != "f470_number" and len({str(v.get(name)) for v in versions}) > 1:
                raise IngestError(f"form {app}: version rows disagree on {name}")
        urls = sorted(_document_url(v.get("f470_number")) or "" for v in versions)
        current = [u for u in urls if "/Current/" in u]
        chosen = (current or urls)[0]
        forms.append({**versions[0], "f470_number": {"url": chosen} if chosen else None})
    return forms


def _document_url(value: object) -> str | None:
    if isinstance(value, dict):
        return str(value.get("url")) if value.get("url") else None
    return str(value) if value else None


def _description(row: dict[str, object]) -> str:
    function = str(row.get("function") or "").strip()
    other = str(row.get("other_function") or "").strip()
    return f"{function} - {other}" if function and other else function or other


def _excluded(
    form: dict[str, object], reason: str, detail: str | None, basic: Part, locator: str, extra: str = ""
) -> DemandExcluded:
    return DemandExcluded(
        exclusion_id=_hash(SOURCE_ID, "excluded", form["application_number"], reason, extra),
        source_id=SOURCE_ID,
        form_number=str(form["application_number"]),
        requester_name=str(form.get("billed_entity_name") or "") or None,
        requester_type=str(form.get("applicant_type") or "") or None,
        state=str(form.get("billed_entity_state") or "") or None,
        funding_year=str(form.get("funding_year") or "") or None,
        detail=detail,
        exclusion_reason=reason,
        raw_locator=locator,
        raw_file=basic.fetch.raw_file or "",
        raw_sha256=basic.fetch.sha256 or "",
    )


def _line_exclusion(row: dict[str, object], quantity: int | None) -> tuple[str, str] | None:
    """Reason a service line is out of scope for equipment demand, else None."""
    detail = (
        f"service_type={row.get('service_type')}; function={_description(row)}; "
        f"quantity={row.get('quantity')}; unit={row.get('unit')}"
    )
    if str(row.get("service_type") or "") not in EQUIPMENT_SERVICE_TYPES:
        return "not_equipment_service_type", detail
    if row.get("unit") != EQUIPMENT_UNIT:
        return "unit_not_each", detail
    if quantity is None:
        return "quantity_not_stated", detail
    return None


def _line_locator(part: Part, app: str, row: dict[str, object]) -> str:
    return f"{part.name}.json#application_number={app};line={_hash(*line_key(row), size=12)}"


def _form_exclusion(form: dict[str, object]) -> tuple[str, str] | None:
    if form.get("f470_status") != "Certified":
        return "form_not_certified", f"f470_status={form.get('f470_status')}"
    if not is_eligible_form(form):
        return "applicant_not_school_or_district", f"applicant_type={form.get('applicant_type')}"
    return None


def _record(
    form: dict[str, object], lines: list[dict[str, object]], part: Part, join: JoinResult,
    retrieved_at: str, quantity: int | None,
) -> DemandRequest:
    row = lines[0]
    key = line_key(row)
    line_hash = _hash(*key, size=12)
    app = str(form["application_number"])
    category, comparable = classify_line(
        str(row.get("service_type") or ""), str(row.get("function") or ""), row.get("unit")  # type: ignore[arg-type]
    )
    status = derive_status(
        form.get("f470_status"), form.get("allowable_contract_date"),
        form.get("certified_datetime"), retrieved_at,
    )
    entities = str(row.get("entities") or "")
    manufacturer = " / ".join(
        str(row[k]) for k in ("manufacturer", "other_manufacturer") if row.get(k)
    )
    return DemandRequest(
        request_id=_hash(SOURCE_ID, app, *key),
        source_id=SOURCE_ID,
        source_type="e_rate_form_470",
        request_kind=str(row["service_type"]),
        item_description=_description(row),
        category=category,  # type: ignore[arg-type]
        inventory_comparable=comparable and quantity is not None,
        quantity=quantity,
        quantity_unit=str(row["unit"]) if row.get("unit") else None,
        unit_price=None,
        total_price=None,
        derived_total_price=None,
        currency=None,
        requester_name=str(form["billed_entity_name"]),
        requester_type=str(form["applicant_type"]),
        requester_entity_id=str(form["ben"]),
        ncessch=join.ncessch,
        leaid=join.leaid,
        join_method=join.method,  # type: ignore[arg-type]
        join_confidence=join.confidence,  # type: ignore[arg-type]
        join_note=join.note,
        state=str(form["billed_entity_state"]),
        city=str(form.get("billed_entity_city") or "") or None,
        zip=str(form.get("billed_entity_zip") or "") or None,
        latitude=float(str(form["latitude"])) if form.get("latitude") else None,
        longitude=float(str(form["longitude"])) if form.get("longitude") else None,
        request_date=str(form["certified_datetime"])[:10],
        expiration_date=status.expiration_date,
        demand_status=status.status,  # type: ignore[arg-type]
        demand_evidence=status.evidence,
        status_basis=status.basis,
        funding_year=str(form.get("funding_year") or "") or None,
        form_number=app,
        service_category=str(row.get("service_category") or "") or None,
        manufacturer_text=manufacturer or None,
        entities_served=int(entities) if entities.isdigit() else None,
        form_versions_seen=";".join(sorted({str(r.get("form_version")) for r in lines})),
        source_row_count=len(lines),
        source_url=f"{HOST}/{SERVICES_DATASET}.json",
        source_document_url=_document_url(form.get("f470_number")),
        raw_file=part.fetch.raw_file or "",
        raw_sha256=part.fetch.sha256 or "",
        raw_locator=f"{part.name}.json#application_number={app};line={line_hash}",
        retrieved_at=retrieved_at,
    )


def _group_lines(parts: tuple[Part, ...]) -> dict[str, tuple[Part, dict[tuple[str, ...], list[dict[str, object]]]]]:
    grouped: dict[str, tuple[Part, dict[tuple[str, ...], list[dict[str, object]]]]] = {}
    for part in parts:
        for row in part.rows:
            app = str(row["application_number"])
            _, lines = grouped.setdefault(app, (part, {}))
            lines.setdefault(line_key(row), []).append(row)
    return grouped


def _raw_parts(parts: UsacParts) -> tuple[RawPart, ...]:
    return tuple(
        RawPart(
            raw_file=p.fetch.raw_file or "", source_url=p.fetch.source_url,
            retrieved_at=p.fetch.retrieved_at, http_status=p.fetch.http_status,
            content_type=p.fetch.content_type, bytes=p.fetch.size, sha256=p.fetch.sha256,
            robots_allowed=p.fetch.robots_allowed, robots_note=p.fetch.robots_note,
            rows=len(p.rows),
        )
        for p in parts.all_parts
    )


def build(parts: UsacParts, schools: Sequence[SchoolRecord]) -> DemandResult:
    retrieved_at = parts.basic.fetch.retrieved_at or ""
    index = build_index(schools)
    codes = entity_codes(parts.entities)
    grouped = _group_lines(parts.services)
    basic_locator = "basic.json#application_number={}"
    records: list[DemandRequest] = []
    excluded: list[DemandExcluded] = []
    forms = unique_forms(parts.basic.rows)
    counts = {
        "basic_rows_raw": len(parts.basic.rows),
        "forms_found": len(forms),
        "service_rows_raw": 0,
        "lines_unique": 0,
        "lines_excluded_by_rule": 0,
    }
    for form in forms:
        app = str(form["application_number"])
        locator = basic_locator.format(app)
        reason = _form_exclusion(form)
        if reason:
            excluded.append(_excluded(form, reason[0], reason[1], parts.basic, locator))
            continue
        if app not in grouped:
            excluded.append(_excluded(form, "no_service_lines_in_dataset", None, parts.basic, locator))
            continue
        part, lines_by_key = grouped[app]
        join = join_entity(
            index, str(form["applicant_type"]), str(form["billed_entity_name"]),
            str(form.get("billed_entity_city") or ""), str(form["billed_entity_state"]),
            codes.get(str(form["ben"]), EntityCodes(None, None, None)),
        )
        for lines in lines_by_key.values():
            counts["service_rows_raw"] += len(lines)
            counts["lines_unique"] += 1
            quantity, problem = parse_quantity(lines[0].get("quantity"))
            if problem:
                excluded.append(
                    _excluded(
                        form, "invalid_quantity", problem, parts.basic,
                        _line_locator(part, app, lines[0]), extra=_hash(*line_key(lines[0])),
                    )
                )
                continue
            skip = _line_exclusion(lines[0], quantity)
            if skip:
                excluded.append(
                    _excluded(
                        form, skip[0], skip[1], parts.basic, _line_locator(part, app, lines[0]),
                        extra=_hash(*line_key(lines[0])),
                    )
                )
                counts["lines_excluded_by_rule"] += 1
                continue
            records.append(_record(form, lines, part, join, retrieved_at, quantity))
    return DemandResult(_manifest(parts, records, excluded, counts), _sorted(records), tuple(excluded))


def _sorted(records: list[DemandRequest]) -> tuple[DemandRequest, ...]:
    return tuple(sorted(records, key=lambda r: (r.source_id, r.raw_locator)))


def _manifest(
    parts: UsacParts, records: list[DemandRequest], excluded: list[DemandExcluded],
    counts: dict[str, int],
) -> DatasetManifest:
    form_reasons = {
        reason: sum(1 for e in excluded if e.exclusion_reason == reason)
        for reason in sorted({e.exclusion_reason for e in excluded})
    }
    extracted = len(records) + len(excluded)
    fetches = [p.fetch for p in parts.all_parts]
    return DatasetManifest(
        dataset="demand",
        source_id=SOURCE_ID,
        source_url=f"{HOST}/{BASIC_DATASET}.json; {HOST}/{SERVICES_DATASET}.json; {HOST}/{ENTITY_DATASET}.json",
        retrieved_at=parts.basic.fetch.retrieved_at,
        http_status=200 if all(f.http_status == 200 for f in fetches) else None,
        content_type="application/json",
        bytes=sum(f.size or 0 for f in fetches),
        sha256=None,
        robots_allowed=all(f.robots_allowed for f in fetches),
        robots_note=parts.basic.fetch.robots_note,
        terms_note=TERMS_NOTE,
        extraction_method=(
            "SODA $query per dataset (explicit limit, whitelisted columns); services/entity "
            "queries batched by application number / BEN; lines collapsed on content fields; "
            "INCLUDE RULE: service_type 'Internal Connections', unit 'Each', stated positive "
            "integer quantity (everything else excluded with a reason)"
        ),
        rows_extracted=extracted,
        rows_included=len(records),
        rows_excluded=len(excluded),
        availability_basis=(
            "per form: outstanding_per_source only if Certified and allowable_contract_date "
            "(earliest contract-signing date, not an expiry) is on/after the retrieval date"
        ),
        status="ok",
        error=None,
        notes=(
            "form-level exclusions (not certified, applicant not school/district) are one row per "
            "form; line-level exclusions (not_equipment_service_type, unit_not_each, "
            "quantity_not_stated, invalid_quantity) are one row per unique service line."
        ),
        license_name=LICENSE_NAME,
        license_evidence=LICENSE_EVIDENCE,
        citation=CITATION,
        parts=_raw_parts(parts),
        counts={**counts, **{f"excluded_{k}": v for k, v in form_reasons.items()}},
    )


def ingest(offline: bool, schools: Sequence[SchoolRecord]) -> DemandResult:
    return build(fetch_all(offline), schools)


def raw_path(record: DemandRequest):  # noqa: ANN201
    return DATA_ROOT.parent / record.raw_file
