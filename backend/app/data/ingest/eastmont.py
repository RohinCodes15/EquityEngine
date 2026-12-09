"""Eastmont School District 206 (WA) board memo surplus lists, 2020-06-08 (PDF)."""

from __future__ import annotations

import re
from datetime import datetime

from .build import Candidate, SourceResult, SourceSpec, build_result, failed_result
from .classify import classify_condition
from .common import IngestError, RawFetch, acquire
from .eastmont_tables import RawRow, parse_tables
from .eastmont_tech import parse_tech
from .pdf_text import PdfPage, read_pages

SPEC = SourceSpec(
    source_id="eastmont_206_surplus_2020_06_08",
    url=(
        "https://www.eastmont206.org/school-board/files/documents/Agendas%20and%20Minutes/"
        "2020/June%208-Surplus%20Memo%20and%20Lists.pdf"
    ),
    filename="june-8-surplus-memo-and-lists.pdf",
    source_type="board_record",
    publisher="Eastmont School District 206",
    state="WA",
    terms_note=(
        "Public board packet PDF. robots.txt on the host returned an error page (no rules), "
        "treated as allowed. No terms-of-use restriction reviewed."
    ),
    extraction_method=(
        "pypdf visitor_text x/y fragments; column anchors from header x positions; "
        "tech asset rows aggregated by model"
    ),
    availability_basis=(
        "Memo dated 2020-06-08 asks the board to authorize surplus; nothing states the items "
        "remain available, so all rows are historical"
    ),
)
NULL_MAKES = {"NA", "N/A", "na", "n/a"}
UNIT_QTY = re.compile(
    r"^(\d+)\s*\(?(?:box(?:es)?|sets?|countainers|containers)\)?$", re.I
)
SKIP_ROTATED_PAGES_NOTE = "pages with /Rotate set (19,20) were not extracted: text order unreliable"


def parse_quantity(text: str) -> int | None:
    cleaned = text.strip().replace(",", "")
    if cleaned.isdigit():
        return int(cleaned)
    match = UNIT_QTY.match(cleaned)
    return int(match.group(1)) if match else None


def _memo_date(pages: tuple[PdfPage, ...]) -> tuple[str, str]:
    text = re.sub(r"\s+", " ", pages[0].plain_text)
    match = re.search(r"SUBJECT:.*?DATE:\s*([A-Za-z]+ \d{1,2}, \d{4})", text)
    if not match:
        raise IngestError("eastmont: memo SUBJECT/DATE lines not found on page 1")
    iso = datetime.strptime(match.group(1), "%B %d, %Y").date().isoformat()
    return iso, match.group(0)


def _destination_exclusion(dest: str) -> str | None:
    if not dest or "surplus" in dest.lower():
        return None
    return f"not_surplus_destination: '{dest}'"


def _row_to_candidate(row: RawRow, item_date: str, evidence: str) -> Candidate:
    cells = row.cells
    if row.kind == "furniture":
        description = cells.get("desc", "")
        make = cells.get("make", "")
    else:
        description = cells.get("title", "") or " ".join(
            filter(None, (cells.get("subject", ""), cells.get("publisher", "")))
        )
        make = cells.get("publisher", "") if cells.get("title") else ""
    reason = cells.get("reason", "") or None
    condition = reason if reason and classify_condition(reason) != "unknown" else None
    return Candidate(
        raw_locator=f"p{row.page}:r{row.index}",
        description=description or None,
        quantity=parse_quantity(row.quantity_text),
        quantity_text=row.quantity_text or None,
        item_date=item_date,
        item_date_kind="meeting_date",
        availability="historical",
        availability_evidence=evidence,
        make_model=None if not make or make in NULL_MAKES else make,
        condition=condition,
        location=row.location,
        forced_exclusion=_destination_exclusion(cells.get("dest", "")),
        extra_text=reason,
    )


def parse(data: bytes) -> tuple[tuple[Candidate, ...], str]:
    pages = read_pages(data)
    item_date, evidence = _memo_date(pages)
    usable = tuple(p for p in pages if p.number not in (19, 20))
    rows, leftovers = parse_tables(usable)
    candidates = [_row_to_candidate(r, item_date, evidence) for r in rows]
    candidates.extend(parse_tech(usable, item_date, evidence))
    notes = (
        f"{SKIP_ROTATED_PAGES_NOTE}; unattached continuation text left over: {len(leftovers)}"
    )
    return tuple(candidates), notes


def ingest(offline: bool) -> SourceResult:
    fetch: RawFetch = acquire(SPEC.source_id, SPEC.url, SPEC.filename, offline)
    if not fetch.ok or fetch.body is None:
        return failed_result(SPEC, fetch)
    candidates, notes = parse(fetch.body)
    return build_result(SPEC, fetch, candidates, notes)
