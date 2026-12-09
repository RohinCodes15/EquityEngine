"""NCES CCD 2024-25 school files: source specs and streaming readers (WA and OK rows only)."""

from __future__ import annotations

import csv
import io
import subprocess
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

STATE_FIPS = {"53": "WA", "40": "OK"}
SCHOOL_YEAR = "2024-2025"
DATA_YEAR = 2024  # fall year of the 2024-25 school year (same convention as the Urban portal)

# Header of the headerless pipe-delimited EDGE TXT; taken from the header row of the
# EDGE_GEOCODE_PUBLICSCH_2425.xlsx shipped in the same zip (23 columns, same order).
EDGE_COLUMNS = (
    "NCESSCH", "LEAID", "NAME", "OPSTFIPS", "STREET", "CITY", "STATE", "ZIP", "STFIP", "CNTY",
    "NMCNTY", "LOCALE", "LAT", "LON", "CBSA", "NMCBSA", "CBSATYPE", "CSA", "NMCSA", "CD", "SLDL",
    "SLDU", "SCHOOLYEAR",
)


@dataclass(frozen=True)
class NcesFile:
    key: str
    source_id: str
    url: str
    filename: str
    member: str
    delimiter: str = ","
    header: tuple[str, ...] | None = None
    state_column: str = "ST"
    description: str = ""


_CCD = "https://nces.ed.gov/ccd/Data/zip/"
NCES_FILES: tuple[NcesFile, ...] = (
    NcesFile(
        "directory", "nces_ccd_directory_2425", _CCD + "ccd_sch_029_2425_w_1a_073025.zip",
        "ccd_sch_029_2425_w_1a_073025.zip", "ccd_sch_029_2425_w_1a_073025.csv",
        description="CCD Public School Universe Directory 2024-25 (v.1a)",
    ),
    NcesFile(
        "characteristics", "nces_ccd_characteristics_2425", _CCD + "ccd_sch_129_2425_w_1a_073025.zip",
        "ccd_sch_129_2425_w_1a_073025.zip", "ccd_sch_129_2425_w_1a_073025.csv",
        description="CCD School Characteristics 2024-25 (v.1a)",
    ),
    NcesFile(
        "lunch", "nces_ccd_lunch_2425", _CCD + "ccd_sch_033_2425_l_2a_073025.zip",
        "ccd_sch_033_2425_l_2a_073025.zip", "ccd_sch_033_2425_l_2a_073025.csv",
        description="CCD Lunch Program Eligibility 2024-25 (v.2a)",
    ),
    NcesFile(
        "membership", "nces_ccd_membership_2425", _CCD + "ccd_sch_052_2425_l_1a_073025.zip",
        "ccd_sch_052_2425_l_1a_073025.zip", "ccd_sch_052_2425_l_1a_073025.csv",
        description="CCD Membership 2024-25 (v.1a)",
    ),
    NcesFile(
        "geocode", "nces_edge_geocode_2425",
        "https://nces.ed.gov/programs/edge/data/EDGE_GEOCODE_PUBLICSCH_2425.zip",
        "EDGE_GEOCODE_PUBLICSCH_2425.zip", "EDGE_GEOCODE_PUBLICSCH_2425.TXT",
        delimiter="|", header=EDGE_COLUMNS, state_column="STATE",
        description="EDGE public school geocodes 2024-25 (location, locale)",
    ),
)


@contextmanager
def _open_member(path: Path, member: str) -> Iterator[BinaryIO]:
    """Open one zip member as a byte stream.

    The 2024-25 membership zip uses Deflate64, which Python's zipfile cannot read, so members
    with an unsupported method are streamed through the system `unzip -p` instead.
    """
    with zipfile.ZipFile(path) as archive:
        method = archive.getinfo(member).compress_type
        if method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            with archive.open(member) as handle:
                yield handle
            return
    with subprocess.Popen(  # noqa: S603
        ["unzip", "-p", str(path), member], stdout=subprocess.PIPE
    ) as proc:
        assert proc.stdout is not None
        yield proc.stdout
        proc.stdout.close()
        if proc.wait() != 0:
            raise OSError(f"unzip -p failed for {path.name}:{member} (exit {proc.returncode})")


def iter_state_rows(path: Path, spec: NcesFile) -> Iterator[dict[str, str]]:
    """Stream rows of the zipped delimited member, yielding only WA and OK rows (verbatim text)."""
    with _open_member(path, spec.member) as member:
        text = io.TextIOWrapper(member, encoding="utf-8-sig", newline="")
        reader = csv.reader(text, delimiter=spec.delimiter)
        header = spec.header or tuple(next(reader))
        column = header.index(spec.state_column)
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"{spec.source_id}: row has {len(row)} fields, expected {len(header)}")
            if row[column] in STATE_FIPS.values():
                yield dict(zip(header, row, strict=True))
