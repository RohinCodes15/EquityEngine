"""Frozen manifest models shared by the schools and demand datasets."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .schema import FrozenModel, SourceManifest


class RawPart(FrozenModel):
    """One downloaded raw file (a source may consist of several, e.g. batched API queries)."""

    raw_file: str
    source_url: str
    retrieved_at: str | None
    http_status: int | None
    content_type: str | None
    bytes: int | None
    sha256: str | None
    robots_allowed: bool | None
    robots_note: str
    rows: int | None = None


class DatasetManifest(SourceManifest):
    """SourceManifest plus dataset tag, license evidence and per-part raw file details."""

    dataset: Literal["schools", "demand"]
    license_name: str
    license_evidence: str
    citation: str
    parts: tuple[RawPart, ...] = ()
    counts: dict[str, int] = Field(default_factory=dict)
