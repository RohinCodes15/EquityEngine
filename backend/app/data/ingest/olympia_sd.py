"""Olympia School District (WA) surplus items HTML table."""

from __future__ import annotations

import re
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser

from .build import Candidate, SourceResult, SourceSpec, availability_from_end, build_result, failed_result
from .common import IngestError, RawFetch, acquire

SPEC = SourceSpec(
    source_id="olympia_sd_surplus_items",
    url="https://osd.wednet.edu/surplus-items",
    filename="surplus-items.html",
    source_type="school_district_page",
    publisher="Olympia School District",
    state="WA",
    terms_note=(
        "Public district page; robots.txt allows all with Crawl-delay 5 (honored). "
        "No terms-of-use restriction on automated access was reviewed beyond robots.txt. "
        "The lead URL .../departments/support_services_department/surplus_items now redirects "
        "to a department index page; this URL is the live location of the same list."
    ),
    extraction_method="stdlib html.parser over the single <table> (5 cells per row)",
    availability_basis=(
        "Page states 'Items Available until 6-27-26'; availability is current only if that "
        "date is on or after the retrieval date"
    ),
)


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", unescape("".join(self._cell))).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None


def _parse_us_date(text: str) -> str:
    month, day, year = (int(p) for p in text.split("-"))
    return date(2000 + year, month, day).isoformat()


def parse(html_text: str, retrieved_at: str) -> tuple[Candidate, ...]:
    updated = re.search(r"Last updated:\s*([A-Za-z]+ \d{1,2}, \d{4})", html_text)
    until = re.search(r"Items Available until\s*(\d{1,2}-\d{1,2}-\d{2})", unescape(html_text))
    if not updated or not until:
        raise IngestError("olympia: could not find 'Last updated' or 'Available until' text")
    item_date = datetime.strptime(updated.group(1), "%B %d, %Y").date().isoformat()
    end = _parse_us_date(until.group(1))
    evidence = f"{until.group(0).strip()} (page also states '{updated.group(0)}')"
    availability = availability_from_end(end, retrieved_at)
    parser = _TableParser()
    parser.feed(html_text)
    candidates: list[Candidate] = []
    for index, cells in enumerate(r for r in parser.rows if len(r) == 5 and r[0] != "Item"):
        item, location, desc, qty, condition = cells
        if not item and not qty and not condition:
            continue  # banner row carrying only the availability sentence
        description = desc if desc == item or not item else f"{item} - {desc}"
        qty_text = qty or None
        candidates.append(
            Candidate(
                raw_locator=f"table1:row{index}",
                description=description or None,
                quantity=int(qty) if qty.isdigit() else None,
                quantity_text=qty_text,
                item_date=item_date,
                item_date_kind="list_updated",
                availability=availability,
                availability_evidence=evidence,
                condition=condition or None,
                location=location or None,
            )
        )
    return tuple(candidates)


def ingest(offline: bool) -> SourceResult:
    fetch: RawFetch = acquire(SPEC.source_id, SPEC.url, SPEC.filename, offline)
    if not fetch.ok or fetch.body is None or fetch.retrieved_at is None:
        return failed_result(SPEC, fetch)
    return build_result(SPEC, fetch, parse(fetch.body.decode("utf-8", "replace"), fetch.retrieved_at))
