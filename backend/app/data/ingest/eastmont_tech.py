"""Eastmont 'TECH DEPT SURPLUS - JUNE 2020' asset tables, aggregated by model.

The source lists one asset tag per row and has no quantity column. Quantity here is the
count of listed asset rows for each (asset type, manufacturer, model); this derivation is
recorded in quantity_text.
"""

from __future__ import annotations

from collections import Counter

from .build import Candidate
from .pdf_text import PdfPage, group_lines

TECH_TITLE = "TECH DEPT SURPLUS - JUNE 2020"
EXPECTED_FRAGMENTS = 5  # asset no, type, manufacturer, model, serial


def parse_tech(
    pages: tuple[PdfPage, ...], item_date: str, evidence: str
) -> tuple[Candidate, ...]:
    counts: Counter[tuple[str, str, str]] = Counter()
    page_span: dict[tuple[str, str, str], list[int]] = {}
    odd: list[Candidate] = []
    for page in pages:
        lines = group_lines(page.fragments)
        if not any(TECH_TITLE in " ".join(f.text for f in line) for line in lines):
            continue
        for index, line in enumerate(lines):
            tokens = " ".join(f.text for f in line).split()
            if not tokens or not tokens[0].isdigit() or len(tokens[0]) < 4:
                continue
            if len(tokens) != EXPECTED_FRAGMENTS:
                odd.append(
                    Candidate(
                        raw_locator=f"tech:p{page.number}:l{index}",
                        description=None,
                        quantity=None,
                        quantity_text=None,
                        item_date=item_date,
                        item_date_kind="meeting_date",
                        availability="historical",
                        availability_evidence=evidence,
                        location="TECH DEPT SURPLUS",
                    )
                )
                continue
            key = (tokens[1], tokens[2], tokens[3])
            counts[key] += 1
            page_span.setdefault(key, []).append(page.number)
    out: list[Candidate] = []
    for key in sorted(counts):
        asset_type, maker, model = key
        pages_seen = page_span[key]
        out.append(
            Candidate(
                raw_locator=f"tech:pp{min(pages_seen)}-{max(pages_seen)}:{asset_type}|{maker}|{model}",
                description=f"{asset_type} {maker} {model}",
                quantity=counts[key],
                quantity_text=f"{counts[key]} listed asset rows (no quantity column in source)",
                item_date=item_date,
                item_date_kind="meeting_date",
                availability="historical",
                availability_evidence=evidence,
                make_model=f"{maker} {model}",
                location="TECH DEPT SURPLUS",
            )
        )
    return tuple(out + odd)
