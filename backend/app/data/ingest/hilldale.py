"""Hilldale Public Schools (OK) '2025 SURPLUS LIST' numbered PDF list."""

from __future__ import annotations

import re

from .build import Candidate, SourceResult, SourceSpec, build_result, failed_result
from .common import IngestError, RawFetch, acquire
from .pdf_text import read_pages

SPEC = SourceSpec(
    source_id="hilldale_ok_2025_surplus_list",
    url=(
        "https://www.hilldale.k12.ok.us/vimages/shared/vnews/stories/62f3bc1079c76/"
        "2025%20SURPLUS%20LIST.pdf"
    ),
    filename="2025-surplus-list.pdf",
    source_type="school_district_page",
    publisher="Hilldale Public Schools",
    state="OK",
    terms_note=(
        "Public district PDF. robots.txt disallows only survey/feedback/calendar/news browse "
        "paths; the file path is not disallowed. No terms-of-use restriction reviewed."
    ),
    extraction_method="pypdf plain text, one numbered list item per line",
    availability_basis=(
        "Only the heading '2025 SURPLUS LIST.' is given (year only, no date); no statement of "
        "continued availability, so historical"
    ),
)
ITEM_RE = re.compile(r"^(\d+)\.\s+(.*\S)\s*$")
# A leading integer is a quantity only when not followed by a unit/descriptor word.
LEADING_COUNT = re.compile(
    r"^(\d+)\s+(?!shelf\b|drawer\b|gallon\b|door\b|ft\b|foot\b|inch\b|in\b|x\b)(?![\"'x])\S",
    re.I,
)
LOCATION_RE = re.compile(r"\bin (bus barn)\b", re.I)


def parse(data: bytes) -> tuple[Candidate, ...]:
    pages = read_pages(data)
    evidence_match = re.search(r"2025 SURPLUS LIST\.?", pages[0].plain_text)
    if not evidence_match:
        raise IngestError("hilldale: heading '2025 SURPLUS LIST' not found")
    items: list[tuple[int, str, str]] = []  # (item number, text, page-locator)
    for page in pages:
        for line in page.plain_text.splitlines():
            match = ITEM_RE.match(line.strip())
            if match:
                items.append((int(match.group(1)), match.group(2), f"p{page.number}"))
            elif items and line.strip() and not line.strip().startswith("2025 SURPLUS"):
                number, text, loc = items[-1]
                items[-1] = (number, f"{text} {line.strip()}", loc)
    candidates: list[Candidate] = []
    for number, text, page_loc in items:
        count = LEADING_COUNT.match(text)
        location = LOCATION_RE.search(text)
        candidates.append(
            Candidate(
                raw_locator=f"{page_loc}:item{number}",
                description=text,
                quantity=int(count.group(1)) if count else None,
                quantity_text=count.group(1) if count else None,
                item_date="2025",
                item_date_kind="list_updated",
                availability="historical",
                availability_evidence=evidence_match.group(0),
                location=location.group(1) if location else None,
            )
        )
    return tuple(candidates)


def ingest(offline: bool) -> SourceResult:
    fetch: RawFetch = acquire(SPEC.source_id, SPEC.url, SPEC.filename, offline)
    if not fetch.ok or fetch.body is None:
        return failed_result(SPEC, fetch)
    return build_result(SPEC, fetch, parse(fetch.body))
