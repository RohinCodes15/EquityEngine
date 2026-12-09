"""Pure normalization helpers for NCES CCD values (verbatim raw kept; normalized may be null).

NCES encodes missing data as blank counts with a DMS flag in the 2024-25 files and as negative
codes (-1 missing, -2 not applicable, -9 not reported) in older/other releases. Either way the
normalized value is None and the raw text is preserved by the caller.
"""

from __future__ import annotations

import re

VALID_GRADES = frozenset(
    {"PK", "KG", *(f"{n:02d}" for n in range(1, 14)), "UG", "AE"}
)
NEGATIVE_CODES = {"-1": "missing", "-2": "not applicable", "-9": "not reported"}
_DIGITS = re.compile(r"^\d+$")

# Surplus-source districts (LEAIDs verified in the ingested NCES directory) and the inventory
# `publisher` string each one maps to.
SURPLUS_LEAIDS: dict[str, str] = {
    "5306180": "Olympia School District",
    "5302310": "Eastmont School District 206",
    "4014520": "Hilldale Public Schools",
}


def count_value(raw: str | None) -> int | None:
    """Non-negative integer count, else None (blank, negative NCES code, or other text)."""
    if raw is None:
        return None
    text = raw.strip()
    return int(text) if _DIGITS.match(text) else None


def count_code(raw: str | None) -> str | None:
    """Human-readable meaning of a negative NCES code, else None."""
    return NEGATIVE_CODES.get((raw or "").strip())


def grade_value(raw: str | None) -> str | None:
    """Grade code when it is a recognized CCD grade; 'M' (missing) and others become None."""
    text = (raw or "").strip()
    return text if text in VALID_GRADES else None


def float_value(raw: str | None) -> float | None:
    try:
        return float((raw or "").strip())
    except ValueError:
        return None


def text_or_none(raw: str | None) -> str | None:
    text = (raw or "").strip()
    return text or None
