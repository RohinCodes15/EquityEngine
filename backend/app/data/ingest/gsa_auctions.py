"""GSA Auctions API (federal surplus). Only lots whose name states a '(N)' quantity are used."""

from __future__ import annotations

import html
import json
import re

from .build import Candidate, SourceResult, SourceSpec, availability_from_end, build_result, failed_result
from .common import IngestError, RawFetch, acquire

SPEC = SourceSpec(
    source_id="gsa_auctions_active",
    url="https://api.gsa.gov/assets/gsaauctions/v2/auctions?api_key=DEMO_KEY&format=JSON",
    filename="auctions.json",
    source_type="federal_surplus_listing",
    publisher="GSA Auctions (federal agencies)",
    state=None,
    terms_note=(
        "Public GSA API (documented at gsa.github.io/auctions_api, DEMO_KEY permitted). "
        "api.gsa.gov robots.txt returned 404 (no rules). The API answers with a 303 to a signed "
        "S3 object whose host robots.txt returned 403; the redirect is the API's documented "
        "delivery path, so that host's robots could not be evaluated. Contact fields "
        "(contractOfficer, coEmail, coPhone) are deliberately not carried into outputs. "
        "Live data: re-downloads will differ."
    ),
    extraction_method="json: Results[]; quantity only from leading '(N)' in itemName",
    availability_basis=(
        "Per lot: current if aucEndDt is on/after retrieval date and auctionStatus is "
        "Active or Preview, else historical"
    ),
)
QTY_PREFIX = re.compile(r"^\s*\(\s*(\d[\d,]*)\s*\)\s*(.+?)\s*$")
STATED_CONDITION = re.compile(r"This lot is in ([^.]{3,40}?) condition", re.I)
LOT_TEXT_TAGS = re.compile(r"<[^>]+>")
CURRENT_STATUSES = {"active", "preview"}


def _plain(markup: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(LOT_TEXT_TAGS.sub(" ", markup or ""))).strip()


def parse(data: bytes, retrieved_at: str) -> tuple[Candidate, ...]:
    results = json.loads(data).get("Results")
    if not isinstance(results, list):
        raise IngestError("gsa: response has no 'Results' list")
    candidates: list[Candidate] = []
    for row in results:
        match = QTY_PREFIX.match(row.get("itemName") or "")
        if not match:
            continue
        status = str(row.get("auctionStatus") or "")
        end = row.get("aucEndDt")
        if not end:
            raise IngestError(f"gsa: lot {row.get('saleNo')} has no aucEndDt")
        availability = availability_from_end(end, retrieved_at)
        if status.lower() not in CURRENT_STATUSES:
            availability = "historical"
        city = (row.get("propertyCity") or "").strip()
        state = (row.get("propertyState") or "").strip()
        location = ", ".join(p for p in (city, state) if p) or None
        name = match.group(2)
        lot_text = _plain(row.get("lotInfo"))
        stated = STATED_CONDITION.search(lot_text)
        candidates.append(
            Candidate(
                raw_locator=f"saleNo={row.get('saleNo')};lotNo={row.get('lotNo')}",
                description=name,
                quantity=int(match.group(1).replace(",", "")),
                quantity_text=f"({match.group(1)}) prefix in itemName",
                item_date=end,
                item_date_kind="sale_date",
                availability=availability,
                availability_evidence=f"auctionStatus={status}; aucEndDt={end}",
                location=location,
                condition=stated.group(1) if stated else None,
                extra_text=lot_text,
                state=state or None,
            )
        )
    return tuple(candidates)


def ingest(offline: bool) -> SourceResult:
    fetch: RawFetch = acquire(SPEC.source_id, SPEC.url, SPEC.filename, offline)
    if not fetch.ok or fetch.body is None or fetch.retrieved_at is None:
        return failed_result(SPEC, fetch)
    return build_result(SPEC, fetch, parse(fetch.body, fetch.retrieved_at))
