"""Positioned text extraction from PDFs using pypdf (optional 'ingest' extra)."""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass

from .common import IngestError

try:
    from pypdf import PdfReader
except ImportError as exc:  # pragma: no cover - environment dependent
    raise IngestError("pypdf is required for PDF sources: pip install -e '.[ingest]'") from exc

ROW_Y_TOLERANCE = 1.5


@dataclass(frozen=True)
class Fragment:
    x: float
    y: float
    text: str


@dataclass(frozen=True)
class PdfPage:
    number: int
    fragments: tuple[Fragment, ...]
    plain_text: str
    rotated_warning: bool


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def read_pages(data: bytes) -> tuple[PdfPage, ...]:
    """Return every page's text fragments (with x/y) and plain text; flags rotated-text warnings."""
    logger = logging.getLogger("pypdf")
    capture = _Capture()
    logger.addHandler(capture)
    try:
        reader = PdfReader(io.BytesIO(data))
        pages: list[PdfPage] = []
        for number, page in enumerate(reader.pages, start=1):
            capture.messages.clear()
            found: list[Fragment] = []

            def visit(text: str, cm: list[float], tm: list[float], _fd: object, _fs: float) -> None:
                if text.strip():
                    x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                    y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                    found.append(Fragment(round(x, 1), round(y, 1), text.strip()))

            plain = page.extract_text(visitor_text=visit)
            rotated = any("Rotated text" in m for m in capture.messages)
            pages.append(PdfPage(number, tuple(found), plain, rotated))
        return tuple(pages)
    finally:
        logger.removeHandler(capture)


def group_lines(fragments: tuple[Fragment, ...]) -> tuple[tuple[Fragment, ...], ...]:
    """Group fragments into lines (top to bottom), each sorted left to right."""
    ordered = sorted(fragments, key=lambda f: (-f.y, f.x))
    lines: list[list[Fragment]] = []
    for frag in ordered:
        if lines and abs(lines[-1][0].y - frag.y) <= ROW_Y_TOLERANCE:
            lines[-1].append(frag)
        else:
            lines.append([frag])
    return tuple(tuple(sorted(line, key=lambda f: f.x)) for line in lines)
