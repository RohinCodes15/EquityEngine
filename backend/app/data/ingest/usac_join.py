"""Join E-Rate billed entities to the ingested NCES directory (codes first, then exact names).

No fuzzy matching: a name match needs exact equality after lowercasing and collapsing
punctuation, and must be unique. A last-resort district rule (normalized_name_city_state)
drops only a fixed list of generic words and numbers from both names, then requires the
stems to be equal and unique in the state AND the billed city to be a city of that district's
schools in the directory. Codes entered by applicants are accepted only if the resulting
LEAID / NCESSCH exists in the ingested directory and belongs to the billed state.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from .school_schema import SchoolRecord

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
STATE_FIPS = {"WA": "53", "OK": "40"}
GENERIC_WORDS = frozenset(
    {"school", "schools", "district", "dist", "public", "independent", "indep", "isd", "sd",
     "unified", "consolidated", "no", "number", "of", "the", "and"}
)


def stem(text: str | None) -> str:
    """Name with generic district words and pure-number tokens removed (may be empty)."""
    return " ".join(t for t in norm(text).split() if t not in GENERIC_WORDS and not t.isdigit())


def norm(text: str | None) -> str:
    return _NON_ALNUM.sub(" ", (text or "").lower().replace("&", " and ")).strip()


@dataclass(frozen=True)
class EntityCodes:
    state_code: str | None
    district_code: str | None
    building_code: str | None
    conflict: bool = False


@dataclass(frozen=True)
class JoinResult:
    ncessch: str | None
    leaid: str | None
    method: str
    confidence: str
    note: str | None


NO_JOIN = JoinResult(None, None, "none", "none", None)


@dataclass(frozen=True)
class SchoolIndex:
    leaid_state: dict[str, str]
    ncessch: frozenset[str]
    lea_by_name: dict[tuple[str, str], frozenset[str]]
    lea_by_stem: dict[tuple[str, str], frozenset[str]]
    lea_cities: dict[str, frozenset[str]]
    school_by_name_city: dict[tuple[str, str, str], frozenset[str]]


def build_index(schools: Sequence[SchoolRecord]) -> SchoolIndex:
    leas: dict[tuple[str, str], set[str]] = defaultdict(set)
    named: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    stems: dict[tuple[str, str], set[str]] = defaultdict(set)
    cities: dict[str, set[str]] = defaultdict(set)
    for s in schools:
        leas[(s.state, norm(s.lea_name))].add(s.leaid)
        if stem(s.lea_name):
            stems[(s.state, stem(s.lea_name))].add(s.leaid)
        cities[s.leaid].add(norm(s.city))
        named[(s.state, norm(s.school_name), norm(s.city))].add(s.ncessch)
    return SchoolIndex(
        leaid_state={s.leaid: s.state for s in schools},
        ncessch=frozenset(s.ncessch for s in schools),
        lea_by_name={k: frozenset(v) for k, v in leas.items()},
        lea_by_stem={k: frozenset(v) for k, v in stems.items()},
        lea_cities={k: frozenset(v) for k, v in cities.items()},
        school_by_name_city={k: frozenset(v) for k, v in named.items()},
    )


def _from_codes(index: SchoolIndex, state: str, codes: EntityCodes) -> tuple[JoinResult | None, str | None]:
    if codes.conflict:
        return None, "source NCES codes conflict across rows; ignored"
    if not (codes.state_code and codes.district_code):
        return None, None
    leaid = codes.state_code + codes.district_code
    if index.leaid_state.get(leaid) != state:
        return None, f"source NCES code {leaid} not found in ingested {state} directory"
    ncessch = None
    note = None
    if codes.building_code:
        candidate = leaid + codes.building_code.zfill(5)
        if candidate in index.ncessch:
            ncessch = candidate
        else:
            note = f"source building code gives {candidate}, not in ingested directory"
    return JoinResult(
        ncessch, leaid, "source_nces_codes", "source_provided_verified_in_directory", note
    ), None


def _unique(values: frozenset[str] | None) -> str | None:
    return next(iter(values)) if values is not None and len(values) == 1 else None


def join_entity(
    index: SchoolIndex, applicant_type: str, name: str, city: str, state: str, codes: EntityCodes
) -> JoinResult:
    result, note = _from_codes(index, state, codes)
    if result is not None:
        return result
    if applicant_type == "School District":
        leaid = _unique(index.lea_by_name.get((state, norm(name))))
        if leaid:
            return JoinResult(None, leaid, "exact_name_state", "exact_unique_match", note)
        leaid = _unique(index.lea_by_stem.get((state, stem(name))))
        if leaid and stem(name) and norm(city) in index.lea_cities.get(leaid, frozenset()):
            return JoinResult(
                None, leaid, "normalized_name_city_state", "normalized_unique_match",
                f"generic words dropped from both names; billed city '{city}' is a city of this "
                "district's schools in the directory",
            )
    else:
        ncessch = _unique(index.school_by_name_city.get((state, norm(name), norm(city))))
        if ncessch:
            leaid = ncessch[:7]
            return JoinResult(ncessch, leaid, "exact_name_city_state", "exact_unique_match", note)
    return JoinResult(None, None, "none", "none", note)
