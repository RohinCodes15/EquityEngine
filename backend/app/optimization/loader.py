"""Build a Problem from the normalized inventory, demand and matcher output files.

Lots and requests are exactly those that appear in a pair of the chosen scenario. No prices,
transfer costs or supplier offers exist in the data, so every cost is None and there are no
offers. Entity is `requester_entity_id` when present, else `requester_name`.
"""

import csv
from pathlib import Path

from app.optimization.models import (
    SCENARIO_TIERS,
    DemandRequest,
    EligiblePair,
    GeoTier,
    Problem,
    Scenario,
    SupplyLot,
    Tier,
)

ROOT = Path(__file__).resolve().parents[3]
INVENTORY_CSV = ROOT / "data" / "normalized" / "inventory.csv"
DEMAND_CSV = ROOT / "data" / "normalized" / "demand_requests.csv"
MATCHES_CSV = ROOT / "data" / "matching" / "matches.csv"

VALID_TIERS: tuple[Tier, ...] = ("verified_current", "candidate_current", "historical_replay")
VALID_GEO_TIERS: tuple[GeoTier, ...] = ("same_state", "adjacent_state")


class LoaderError(ValueError):
    """An input file is missing a row or disagrees with another file."""


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise LoaderError(f"input file not found: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _quantity(raw: str, what: str) -> int:
    try:
        return int(raw)
    except ValueError as error:
        raise LoaderError(f"{what}: quantity {raw!r} is not a whole number") from error


def _tier(raw: str) -> Tier:
    for tier in VALID_TIERS:
        if raw == tier:
            return tier
    raise LoaderError(f"unknown tier {raw!r} in matches file")


def _geo_tier(raw: str) -> GeoTier:
    for geo in VALID_GEO_TIERS:
        if raw == geo:
            return geo
    raise LoaderError(f"unknown geo_tier {raw!r} in matches file")


def _entity(row: dict[str, str]) -> str:
    entity = row["requester_entity_id"].strip() or row["requester_name"].strip()
    if not entity:
        raise LoaderError(f"request {row['request_id']} has no requester entity id or name")
    return entity


def _index(rows: list[dict[str, str]], key: str) -> dict[str, dict[str, str]]:
    return {row[key]: row for row in rows}


def load_problem(
    scenario: Scenario,
    inventory_csv: Path = INVENTORY_CSV,
    demand_csv: Path = DEMAND_CSV,
    matches_csv: Path = MATCHES_CSV,
) -> Problem:
    allowed = SCENARIO_TIERS[scenario]
    matches = [r for r in _read(matches_csv) if r["tier"] in allowed]
    inventory = _index(_read(inventory_csv), "record_id")
    demand = _index(_read(demand_csv), "request_id")

    lots: dict[str, SupplyLot] = {}
    requests: dict[str, DemandRequest] = {}
    pairs: list[EligiblePair] = []
    for row in matches:
        lot_id, request_id = row["record_id"], row["request_id"]
        if lot_id not in inventory:
            raise LoaderError(f"matches.csv references unknown inventory record {lot_id}")
        if request_id not in demand:
            raise LoaderError(f"matches.csv references unknown demand request {request_id}")
        lot_qty = _quantity(inventory[lot_id]["quantity"], f"inventory {lot_id}")
        request_qty = _quantity(demand[request_id]["quantity"], f"demand {request_id}")
        if lot_qty != _quantity(row["supply_quantity"], f"matches {lot_id}"):
            raise LoaderError(f"supply quantity mismatch for {lot_id} between files")
        if request_qty != _quantity(row["demand_quantity"], f"matches {request_id}"):
            raise LoaderError(f"demand quantity mismatch for {request_id} between files")
        lots.setdefault(
            lot_id, SupplyLot(lot_id=lot_id, device_type=row["device_type"], quantity=lot_qty)
        )
        requests.setdefault(
            request_id,
            DemandRequest(
                request_id=request_id,
                entity_id=_entity(demand[request_id]),
                device_type=row["device_type"],
                quantity=request_qty,
            ),
        )
        pairs.append(
            EligiblePair(
                lot_id=lot_id,
                request_id=request_id,
                tier=_tier(row["tier"]),
                geo_tier=_geo_tier(row["geo_tier"]),
                flags=tuple(f for f in row["flags"].split(";") if f),
            )
        )
    return Problem(
        lots=tuple(sorted(lots.values(), key=lambda x: x.lot_id)),
        requests=tuple(sorted(requests.values(), key=lambda x: x.request_id)),
        pairs=tuple(pairs),
    )
