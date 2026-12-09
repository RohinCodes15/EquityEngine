"""Export every open U.S. public elementary, middle and high school for the website.

Joins four NCES Common Core of Data 2024-25 files (public domain):
  directory  (name, address, phone, website, level, status, type)
  geocode    (latitude, longitude; NCES EDGE)
  membership (total students)
  lunch      (students eligible for free or reduced-price lunch = "low-income")

Writes, under frontend/public/data/:
  cells/<lat>_<lon>.json  schools grouped into 1x1 degree cells (loaded by location)
  places.json             city and ZIP centroids for the location search

    python -m app.data.export_schools
"""

import csv
import io
import itertools
import json
import math
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from app.data.ingest.nces_files import _open_member

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "frontend" / "public" / "data"

DIRECTORY = (RAW / "nces_ccd_directory_2425" / "ccd_sch_029_2425_w_1a_073025.zip", "ccd_sch_029_2425_w_1a_073025.csv")
GEOCODE = (RAW / "nces_edge_geocode_2425" / "EDGE_GEOCODE_PUBLICSCH_2425.zip", "EDGE_GEOCODE_PUBLICSCH_2425.TXT")
MEMBERSHIP = (RAW / "nces_ccd_membership_2425" / "ccd_sch_052_2425_l_1a_073025.zip", "ccd_sch_052_2425_l_1a_073025.csv")
LUNCH = (RAW / "nces_ccd_lunch_2425" / "ccd_sch_033_2425_l_2a_073025.zip", "ccd_sch_033_2425_l_2a_073025.csv")

OPEN_STATUSES = {"Open", "New", "Added", "Reopened", "Changed Boundary/Agency"}
SCHOOL_TYPES = {"Regular School"}
LEVELS = {"Elementary": "E", "Middle": "M", "High": "H", "Secondary": "H"}


def _rows(
    source: tuple[Path, str], delimiter: str = ",", header: bool = True, keep: str | None = None
) -> Iterator[list[str] | dict[str, str]]:
    """Rows of one zip member. `keep` skips lines without that text before CSV parsing (fast)."""
    path, member = source
    with _open_member(path, member) as raw:
        text: Iterator[str] = io.TextIOWrapper(raw, encoding="latin-1", newline="")
        if keep is not None:
            first = next(text)
            text = itertools.chain([first], (line for line in text if keep in line))
        if header:
            yield from csv.DictReader(text, delimiter=delimiter)
        else:
            yield from csv.reader(text, delimiter=delimiter)


def _int(text: str) -> int | None:
    try:
        value = int(text)
    except ValueError:
        return None
    return value if value >= 0 else None


def _phone(text: str) -> str:
    digits = "".join(ch for ch in text if ch.isdigit())
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:10]}" if len(digits) == 10 else ""


def _title(text: str) -> str:
    """NCES names are sometimes all caps ("TIMBERLAKE ES"); keep mixed-case names as given."""
    return text.title() if text.isupper() else text


def load_directory() -> dict[str, dict[str, object]]:
    schools: dict[str, dict[str, object]] = {}
    for row in _rows(DIRECTORY):
        assert isinstance(row, dict)
        level = LEVELS.get(row["LEVEL"])
        if not level or row["SY_STATUS_TEXT"] not in OPEN_STATUSES or row["SCH_TYPE_TEXT"] not in SCHOOL_TYPES:
            continue
        website = row["WEBSITE"].strip()
        if website and not website.startswith("http"):
            website = "http://" + website
        schools[row["NCESSCH"]] = {
            "name": _title(row["SCH_NAME"].strip()),
            "district": _title(row["LEA_NAME"].strip()),
            "level": level,
            "street": _title(row["LSTREET1"].strip()),
            "city": _title(row["LCITY"].strip()),
            "state": row["LSTATE"].strip(),
            "zip": row["LZIP"].strip()[:5],
            "phone": _phone(row["PHONE"]),
            "web": website,
        }
    return schools


def load_geocodes() -> dict[str, tuple[float, float]]:
    points: dict[str, tuple[float, float]] = {}
    for row in _rows(GEOCODE, delimiter="|", header=False):
        assert isinstance(row, list)
        try:
            points[row[0]] = (float(row[12]), float(row[13]))
        except (IndexError, ValueError):
            continue
    return points


def load_students() -> dict[str, int]:
    totals: dict[str, int] = {}
    for row in _rows(MEMBERSHIP, keep="Education Unit Total"):
        assert isinstance(row, dict)
        if row["TOTAL_INDICATOR"].startswith("Education Unit Total"):
            count = _int(row["STUDENT_COUNT"])
            if count is not None:
                totals[row["NCESSCH"]] = count
    return totals


def load_low_income() -> dict[str, int]:
    """Students eligible for free or reduced-price lunch. Uses the school total when reported
    (some states report only that), else free + reduced, else Direct Certification (common
    under community eligibility)."""
    total: dict[str, int] = {}
    parts: dict[str, int] = defaultdict(int)
    direct: dict[str, int] = {}
    for row in _rows(LUNCH):
        assert isinstance(row, dict)
        count = _int(row["STUDENT_COUNT"])
        if count is None:
            continue
        sid, group, program = row["NCESSCH"], row["DATA_GROUP"], row["LUNCH_PROGRAM"]
        if group == "Direct Certification":
            direct[sid] = count
        elif row["TOTAL_INDICATOR"].startswith("Education Unit Total"):
            total[sid] = count
        elif program in ("Free lunch qualified", "Reduced-price lunch qualified"):
            parts[sid] += count
    return {**direct, **parts, **total}


def build() -> tuple[int, int]:
    schools = load_directory()
    points = load_geocodes()
    students = load_students()
    low_income = load_low_income()

    cells: dict[str, list[list[object]]] = defaultdict(list)
    cities: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
    zips: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    kept = 0
    for sid, s in schools.items():
        point, total, poor = points.get(sid), students.get(sid), low_income.get(sid)
        if point is None or not total or poor is None:
            continue
        poor = min(poor, total)
        lat, lon = point
        cells[f"{math.floor(lat)}_{math.floor(lon)}"].append(
            [sid, s["name"], s["level"], s["street"], s["city"], s["state"], s["zip"], s["phone"],
             s["web"], round(lat, 5), round(lon, 5), total, poor, s["district"]]
        )
        cities[(str(s["city"]), str(s["state"]))].append(point)
        if s["zip"]:
            zips[str(s["zip"])].append((lat, lon, str(s["state"])))
        kept += 1

    (OUT / "cells").mkdir(parents=True, exist_ok=True)
    for old in (OUT / "cells").glob("*.json"):
        old.unlink()
    for key, rows in cells.items():
        rows.sort(key=lambda r: str(r[0]))
        (OUT / "cells" / f"{key}.json").write_text(json.dumps(rows, separators=(",", ":")), encoding="utf-8")

    def centroid(pts: list[tuple[float, float]]) -> tuple[float, float]:
        return round(sum(p[0] for p in pts) / len(pts), 4), round(sum(p[1] for p in pts) / len(pts), 4)

    places: list[list[object]] = []
    for (city, state), pts in cities.items():
        places.append([f"{city}, {state}", *centroid(pts), len(pts)])
    for code, zpts in zips.items():
        places.append([f"{code} ({zpts[0][2]})", *centroid([(p[0], p[1]) for p in zpts]), len(zpts)])
    places.sort(key=lambda p: (-int(p[3]), str(p[0])))  # type: ignore[call-overload]
    (OUT / "places.json").write_text(json.dumps(places, separators=(",", ":")), encoding="utf-8")
    return kept, len(cells)


def main() -> None:
    kept, cells = build()
    print(f"exported {kept} schools in {cells} cells to {OUT}")


if __name__ == "__main__":
    main()
