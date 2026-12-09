"""Compare randomly chosen normalized records against their raw files.

Usage (from backend/): python -m app.data.ingest.spot_check [--n 12] [--seed 7]
Checks: description words and quantity appear in the raw page/row text (PDF/HTML) or in the
raw JSON lot (GSA); tech rows are re-counted from the raw pages.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from html import unescape
from pathlib import Path

from .common import DATA_ROOT
from .pdf_text import read_pages
from .validate import load_outputs

WORD = re.compile(r"[A-Za-z0-9]+")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", unescape(text)).lower()


def _words_present(description: str, haystack: str) -> bool:
    return all(w.lower() in haystack for w in WORD.findall(description))


def _check_pdf(record: dict[str, object], raw: Path) -> tuple[bool, str]:
    pages = read_pages(raw.read_bytes())
    locator = str(record["raw_locator"])
    if locator.startswith("tech:"):
        key = locator.rsplit(":", 1)[1]
        asset_type, maker, model = key.split("|")
        pattern = re.compile(rf"\b\d{{4,}}\s+{asset_type}\s+{maker}\s+{re.escape(model)}\s+\S+\s*$")
        rows = sum(
            1
            for page in pages
            for frag in page.fragments
            if pattern.search(frag.text)
        )
        return rows == record["quantity"], f"recounted {rows} asset rows vs quantity {record['quantity']}"
    page_no = int(locator.split(":")[0].lstrip("p"))
    text = _norm(pages[page_no - 1].plain_text)
    found_desc = _words_present(str(record["description"]), text)
    found_qty = re.search(rf"(?<![\w.]){record['quantity']}(?![\w.])", text) is not None
    return found_desc and found_qty, f"page {page_no}: description={found_desc} quantity={found_qty}"


def _check_html(record: dict[str, object], raw: Path) -> tuple[bool, str]:
    text = _norm(re.sub(r"<[^>]+>", " ", raw.read_text("utf-8", "replace")))
    found_desc = _words_present(str(record["description"]).replace(" - ", " "), text)
    found_qty = f" {record['quantity']} " in text
    return found_desc and found_qty, f"html: description={found_desc} quantity={found_qty}"


def _check_gsa(record: dict[str, object], raw: Path) -> tuple[bool, str]:
    sale, lot = (part.split("=")[1] for part in str(record["raw_locator"]).split(";"))
    for row in json.loads(raw.read_text()).get("Results", []):
        if row.get("saleNo") == sale and row.get("lotNo") == lot:
            name = str(row.get("itemName"))
            ok = str(record["description"]) in name and f"({record['quantity']})" in name
            return ok, f"json itemName={name!r}"
    return False, "lot not found in raw JSON"


def check(record: dict[str, object]) -> tuple[bool, str]:
    raw = DATA_ROOT.parent / str(record["raw_file"])
    if raw.suffix == ".pdf":
        return _check_pdf(record, raw)
    if raw.suffix == ".html":
        return _check_html(record, raw)
    return _check_gsa(record, raw)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=12)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    records, _ = load_outputs()
    sample = random.Random(args.seed).sample(records, min(args.n, len(records)))
    failures = 0
    for record in sample:
        ok, detail = check(record)
        failures += 0 if ok else 1
        print(f"{'MATCH' if ok else 'MISMATCH'} {record['source_id']} {record['raw_locator']} "
              f"[{record['description']!r} x{record['quantity']}] {detail}")
    print(f"spot-check: {len(sample) - failures}/{len(sample)} match")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
