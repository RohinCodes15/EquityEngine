"""Frozen models for normalized inventory records, exclusions and manifests."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["school_district_page", "board_record", "federal_surplus_listing"]
Category = Literal[
    "computers_it", "furniture", "audio_visual", "science_shop_lab", "facility_kitchen_hvac"
]
ConditionClass = Literal["working", "fair", "poor", "unknown"]
ItemDateKind = Literal["list_updated", "meeting_date", "sale_date"]
Availability = Literal["current", "historical"]

CATEGORIES: tuple[str, ...] = (
    "computers_it",
    "furniture",
    "audio_visual",
    "science_shop_lab",
    "facility_kitchen_hvac",
)


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class InventoryRecord(FrozenModel):
    record_id: str
    source_id: str
    source_type: SourceType
    publisher: str
    state: str | None
    category: Category
    description: str = Field(min_length=1)
    make_model: str | None
    quantity: int = Field(gt=0)
    condition: str | None
    condition_class: ConditionClass
    location: str | None
    item_date: str
    item_date_kind: ItemDateKind
    availability: Availability
    availability_evidence: str
    source_url: str
    raw_file: str
    raw_sha256: str
    raw_locator: str


class ExcludedRecord(FrozenModel):
    record_id: str
    source_id: str
    publisher: str
    description: str | None
    quantity_text: str | None
    condition: str | None
    location: str | None
    raw_locator: str
    raw_file: str
    raw_sha256: str
    exclusion_reason: str


class SourceManifest(FrozenModel):
    source_id: str
    source_url: str
    retrieved_at: str | None
    http_status: int | None
    content_type: str | None
    bytes: int | None
    sha256: str | None
    robots_allowed: bool | None
    robots_note: str
    terms_note: str
    extraction_method: str
    rows_extracted: int
    rows_included: int
    rows_excluded: int
    availability_basis: str
    status: Literal["ok", "failed"]
    error: str | None = None
    notes: str | None = None
