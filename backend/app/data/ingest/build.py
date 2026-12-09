"""Turn parsed candidate rows into included/excluded records plus a manifest."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date

from .classify import classify_category, classify_condition, find_exclusion
from .common import RawFetch
from .schema import ExcludedRecord, InventoryRecord, SourceManifest


@dataclass(frozen=True)
class SourceSpec:
    source_id: str
    url: str
    filename: str
    source_type: str
    publisher: str
    state: str | None
    terms_note: str
    extraction_method: str
    availability_basis: str


@dataclass(frozen=True)
class Candidate:
    """One parsed source row. quantity is None unless the source states an integer."""

    raw_locator: str
    description: str | None
    quantity: int | None
    quantity_text: str | None
    item_date: str
    item_date_kind: str
    availability: str
    availability_evidence: str
    make_model: str | None = None
    condition: str | None = None
    location: str | None = None
    forced_exclusion: str | None = None
    extra_text: str | None = None
    state: str | None = None


@dataclass(frozen=True)
class SourceResult:
    manifest: SourceManifest
    records: tuple[InventoryRecord, ...]
    excluded: tuple[ExcludedRecord, ...]


def make_record_id(source_id: str, raw_locator: str) -> str:
    return hashlib.sha256(f"{source_id}|{raw_locator}".encode()).hexdigest()[:16]


def availability_from_end(end_date: str, retrieved_at: str) -> str:
    """current when the stated end date is on/after the retrieval date, else historical."""
    return "current" if date.fromisoformat(end_date) >= date.fromisoformat(retrieved_at[:10]) else "historical"


def _category_text(c: Candidate) -> str:
    return f"{c.description or ''} {c.make_model or ''}".strip()


def _exclusion_reason(c: Candidate) -> str | None:
    if not c.description or not c.description.strip():
        return "no_description"
    if c.quantity is None or c.quantity <= 0:
        return "no_quantity"
    if c.forced_exclusion:
        return c.forced_exclusion
    reason = find_exclusion(c.description, c.condition, c.extra_text)
    if reason:
        return reason
    if classify_category(_category_text(c)) is None:
        return "category_out_of_scope"
    return None


def _manifest(
    spec: SourceSpec, fetch: RawFetch, extracted: int, included: int, notes: str | None
) -> SourceManifest:
    return SourceManifest(
        source_id=spec.source_id,
        source_url=spec.url,
        retrieved_at=fetch.retrieved_at,
        http_status=fetch.http_status,
        content_type=fetch.content_type,
        bytes=fetch.size,
        sha256=fetch.sha256,
        robots_allowed=fetch.robots_allowed,
        robots_note=fetch.robots_note,
        terms_note=spec.terms_note,
        extraction_method=spec.extraction_method,
        rows_extracted=extracted,
        rows_included=included,
        rows_excluded=extracted - included,
        availability_basis=spec.availability_basis,
        status="ok" if fetch.ok else "failed",
        error=fetch.error,
        notes=notes,
    )


def failed_result(spec: SourceSpec, fetch: RawFetch) -> SourceResult:
    return SourceResult(_manifest(spec, fetch, 0, 0, None), (), ())


def build_result(
    spec: SourceSpec,
    fetch: RawFetch,
    candidates: tuple[Candidate, ...],
    notes: str | None = None,
) -> SourceResult:
    records: list[InventoryRecord] = []
    excluded: list[ExcludedRecord] = []
    raw_file = fetch.raw_file or ""
    raw_sha = fetch.sha256 or ""
    for c in candidates:
        rid = make_record_id(spec.source_id, c.raw_locator)
        reason = _exclusion_reason(c)
        if reason is not None:
            excluded.append(
                ExcludedRecord(
                    record_id=rid,
                    source_id=spec.source_id,
                    publisher=spec.publisher,
                    description=c.description,
                    quantity_text=c.quantity_text,
                    condition=c.condition,
                    location=c.location,
                    raw_locator=c.raw_locator,
                    raw_file=raw_file,
                    raw_sha256=raw_sha,
                    exclusion_reason=reason,
                )
            )
            continue
        assert c.description is not None and c.quantity is not None  # guarded by reason check
        category = classify_category(_category_text(c))
        assert category is not None
        records.append(
            InventoryRecord(
                record_id=rid,
                source_id=spec.source_id,
                source_type=spec.source_type,  # type: ignore[arg-type]
                publisher=spec.publisher,
                state=c.state or spec.state,
                category=category,  # type: ignore[arg-type]
                description=c.description,
                make_model=c.make_model,
                quantity=c.quantity,
                condition=c.condition,
                condition_class=classify_condition(c.condition),  # type: ignore[arg-type]
                location=c.location,
                item_date=c.item_date,
                item_date_kind=c.item_date_kind,  # type: ignore[arg-type]
                availability=c.availability,  # type: ignore[arg-type]
                availability_evidence=c.availability_evidence,
                source_url=spec.url,
                raw_file=raw_file,
                raw_sha256=raw_sha,
                raw_locator=c.raw_locator,
            )
        )
    manifest = _manifest(spec, fetch, len(candidates), len(records), notes)
    return SourceResult(manifest, tuple(records), tuple(excluded))
