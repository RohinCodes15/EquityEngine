"""Column-aware parsing of Eastmont SD 206 surplus request tables (positioned PDF text).

Each table row ends on the line holding the quantity; wrapped cell lines above it (with no
quantity) belong to the next quantity line. Columns come from header x positions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .pdf_text import Fragment, PdfPage, group_lines

X_TOLERANCE = 1.5
MAX_QTY_CELL_CHARS = 20


@dataclass(frozen=True)
class Anchors:
    kind: str  # "furniture" or "curriculum"
    qty_end: float
    cols: tuple[tuple[str, float], ...]  # (name, x) sorted by x
    dest_x: float | None


@dataclass(frozen=True)
class RawRow:
    page: int
    index: int
    location: str | None
    kind: str
    quantity_text: str
    cells: dict[str, str]


@dataclass
class _State:
    """Mutable cursor used only inside parse_tables; never escapes."""

    anchors: Anchors | None = None
    location: str | None = None
    title_pending: bool = False
    pending: dict[str, list[str]] = field(default_factory=dict)


def _text(line: tuple[Fragment, ...]) -> str:
    return " ".join(f.text for f in line)


def _x_of(frags: list[Fragment], *needles: str) -> float | None:
    for needle in needles:
        for f in frags:
            if needle.lower() in f.text.lower():
                return f.x
    return None


def build_anchors(frags: list[Fragment]) -> Anchors | None:
    dest = _x_of(frags, "To Surplus")
    if _x_of(frags, "Description of Item") is not None:
        names = {
            "inventory": _x_of(frags, "Number", "Inventory"),
            "make": _x_of(frags, "Make/Model"),
            "desc": _x_of(frags, "Description of Item"),
            "reason": _x_of(frags, "Needed in Building", "Reason"),
        }
        kind = "furniture"
    elif _x_of(frags, "Subject Area") is not None:
        names = {
            "subject": _x_of(frags, "Subject Area"),
            "publisher": _x_of(frags, "Publisher"),
            "title": _x_of(frags, "Title"),
        }
        kind = "curriculum"
    else:
        return None
    cols = tuple(sorted(((n, x) for n, x in names.items() if x is not None), key=lambda c: c[1]))
    if not cols:
        return None
    return Anchors(kind, cols[0][1] - X_TOLERANCE, cols, dest)


def classify_column(anchors: Anchors, x: float) -> str:
    if x < anchors.qty_end:
        return "qty"
    if anchors.dest_x is not None and x >= anchors.dest_x - X_TOLERANCE:
        return "dest"
    current = "other"
    for name, col_x in anchors.cols:
        if x >= col_x - X_TOLERANCE:
            current = name
    if anchors.kind == "furniture":
        reason_x = dict(anchors.cols).get("reason")
        if current == "reason" and reason_x is not None and x > reason_x + X_TOLERANCE:
            return "other"
    if anchors.kind == "curriculum" and current == "title":
        title_x = dict(anchors.cols)["title"]
        if x > title_x + 3 * X_TOLERANCE:
            return "other"
    return current


def _title_to_location(title: str) -> str | None:
    cleaned = re.sub(r"\s+", " ", title).strip()
    if cleaned.lower().startswith("school name"):
        return None  # unfilled template header: no school stated
    head = re.sub(
        r"\s*-?\s*(?:Furniture\s*&\s*Equipment|Curriculum)\s+Surplus List.*$", "", cleaned, flags=re.I
    )
    head = head.split(" - ")[0].strip()
    return re.sub(r"\s+\d{4}-\d{4}$", "", head) or None


def _merge(pending: dict[str, list[str]], line_cells: dict[str, list[str]]) -> dict[str, str]:
    names = set(pending) | set(line_cells)
    return {n: " ".join(pending.get(n, []) + line_cells.get(n, [])).strip() for n in names}


def parse_tables(pages: tuple[PdfPage, ...]) -> tuple[tuple[RawRow, ...], tuple[str, ...]]:
    """Return (rows, leftover continuation texts that never met a quantity line)."""
    state = _State()
    rows: list[RawRow] = []
    recent: list[Fragment] = []
    for page in pages:
        index = 0
        lines = group_lines(page.fragments)
        for pos, line in enumerate(lines):
            text = _text(line)
            if "TECH DEPT SURPLUS" in text:
                break  # tech asset pages are handled by eastmont_tech
            next_text = _text(lines[pos + 1]) if pos + 1 < len(lines) else ""
            if next_text.startswith("Surplus Procedure"):
                state.location = _title_to_location(text)  # this line is a section title
                state.title_pending = True
                state.anchors, state.pending, recent = None, {}, []
                continue
            if text.startswith("Surplus Procedure"):
                continue
            if any(f.text.strip() == "Quantity" for f in line):
                state.anchors = build_anchors(recent + list(line))
                state.pending, recent = {}, []
                if not state.title_pending:
                    state.location = None  # new table with no title line: school not stated
                state.title_pending = False
                continue
            if state.anchors is None:
                recent = (recent + list(line))[-12:]
                continue
            recent = (recent + list(line))[-12:]
            cells: dict[str, list[str]] = {}
            for frag in line:
                cells.setdefault(classify_column(state.anchors, frag.x), []).append(frag.text)
            if "qty" not in cells:
                for name, parts in cells.items():
                    state.pending.setdefault(name, []).extend(parts)
                continue
            if len(" ".join(cells["qty"])) > MAX_QTY_CELL_CHARS:
                continue  # instruction/heading text, not a row
            merged = _merge(state.pending, cells)
            state.pending = {}
            rows.append(
                RawRow(page.number, index, state.location, state.anchors.kind, merged.pop("qty"), merged)
            )
            index += 1
    leftovers = tuple(" ".join(parts) for parts in state.pending.values() if parts)
    return tuple(rows), leftovers
