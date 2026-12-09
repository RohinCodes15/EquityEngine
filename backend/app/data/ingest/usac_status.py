"""demand_status for an E-Rate Form 470, derived only from dates in the source record.

The USAC dictionary defines allowable_contract_date as the "Earliest date on which an applicant
can sign a contract ... 28 days after the certified date". It is the end of the minimum bidding
window, not a stated expiry, and the source says nothing about fulfilment afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

DICTIONARY = (
    "USAC dictionary: allowable_contract_date = earliest date on which an applicant can sign a "
    "contract, 28 days after the certified date"
)


@dataclass(frozen=True)
class StatusResult:
    status: str
    expiration_date: str | None
    evidence: str
    basis: str


def _iso_date(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def derive_status(
    f470_status: object, allowable: object, certified: object, retrieved_at: str
) -> StatusResult:
    evidence = (
        f"f470_status={f470_status}; certified_datetime={certified}; "
        f"allowable_contract_date={allowable}"
    )
    retrieved = date.fromisoformat(retrieved_at[:10])
    window_end = _iso_date(allowable)
    if f470_status != "Certified" or window_end is None or _iso_date(certified) is None:
        return StatusResult(
            "unverified", None, evidence,
            "status is not Certified or a date is missing/unparseable in the source record",
        )
    window = window_end.isoformat()
    if window_end >= retrieved:
        return StatusResult(
            "outstanding_per_source", window, evidence,
            f"Certified and allowable_contract_date {window} is on/after retrieval date "
            f"{retrieved}, so the source shows the minimum bidding window still open; "
            f"expiration_date is that date, not a stated expiry. {DICTIONARY}",
        )
    return StatusResult(
        "historical", window, evidence,
        f"allowable_contract_date {window} is before retrieval date {retrieved}; the source "
        f"shows no later date or fulfilment status. {DICTIONARY}",
    )
