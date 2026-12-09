"""Frozen models for normalized resource-request (demand) records and their exclusions."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import Field

from .schema import FrozenModel

DemandSourceType = Literal[
    "e_rate_form_470", "donorschoose_open_data", "donorschoose_api", "district_document"
]
DemandCategory = Literal[
    "computers_it", "furniture", "audio_visual", "science_shop_lab", "facility_kitchen_hvac",
    "other",
]
DemandStatus = Literal["historical", "outstanding_per_source", "unverified"]
JoinMethod = Literal[
    "source_nces_codes", "exact_name_state", "exact_name_city_state", "normalized_name_city_state",
    "none",
]
JoinConfidence = Literal[
    "source_provided_verified_in_directory", "exact_unique_match", "normalized_unique_match",
    "none",
]

DEMAND_STATUSES: tuple[str, ...] = ("historical", "outstanding_per_source", "unverified")


class DemandRequest(FrozenModel):
    request_id: str
    source_id: str
    source_type: DemandSourceType
    request_kind: str
    item_description: str = Field(min_length=1)
    category: DemandCategory
    inventory_comparable: bool
    quantity: int | None = Field(default=None, gt=0)
    quantity_unit: str | None
    unit_price: Decimal | None = Field(default=None, ge=0)
    total_price: Decimal | None = Field(default=None, ge=0)
    derived_total_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None
    requester_name: str = Field(min_length=1)
    requester_type: str
    requester_entity_id: str | None
    ncessch: str | None = Field(default=None, pattern=r"^\d{12}$")
    leaid: str | None = Field(default=None, pattern=r"^\d{7}$")
    join_method: JoinMethod
    join_confidence: JoinConfidence
    join_note: str | None
    state: str
    city: str | None
    zip: str | None
    latitude: float | None
    longitude: float | None
    request_date: str
    expiration_date: str | None
    demand_status: DemandStatus
    demand_evidence: str
    status_basis: str
    funding_year: str | None
    form_number: str | None
    service_category: str | None
    manufacturer_text: str | None
    entities_served: int | None
    form_versions_seen: str | None
    source_row_count: int = Field(ge=1)
    source_url: str
    source_document_url: str | None
    raw_file: str
    raw_sha256: str
    raw_locator: str
    retrieved_at: str


class DemandExcluded(FrozenModel):
    exclusion_id: str
    source_id: str
    form_number: str | None
    requester_name: str | None
    requester_type: str | None
    state: str | None
    funding_year: str | None
    detail: str | None
    exclusion_reason: str
    raw_locator: str
    raw_file: str
    raw_sha256: str
