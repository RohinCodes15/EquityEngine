"""Documented keyword rules: category, condition class and exclusion reasons.

All rules are simple regexes over source text. Nothing is inferred beyond them.
Category rules are tried in order; the first match wins.
"""

from __future__ import annotations

import re

_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "furniture",
        re.compile(
            r"\btv carts?\b|cubicle desktops?|\b(?:monitor|computer|printer) (?:stands?|tables?|desks?)\b|podi(?:um|em)",
            re.I,
        ),
    ),
    ("audio_visual", re.compile(r"\bspeakers?\b|\bspeaker system|sound systems?", re.I)),
    (
        "computers_it",
        re.compile(
            r"chromebook|laptop|\bdesktops?\b|computer lab|\bcomputers?\b(?! tables?)|\bpcs?\b|ipad|"
            r"tablet|printer|wireless access point|\bnetwork\b|router|voip|\bswitch(?:es)?\b|"
            r"\bserver|\bmonitors?\b|copier|keyboard",
            re.I,
        ),
    ),
    (
        "audio_visual",
        re.compile(
            r"\btvs?\b|television|projector|speaker|headphone|\bcamera|microphone|spotlight|"
            r"sound system|closed circuit|\bdvd (?:player|recorder)|\bvcr|\bvhs|with dvd|listening station|cassette|video system|"
            r"smartboard|promethean|amplifier",
            re.I,
        ),
    ),
    (
        "science_shop_lab",
        re.compile(
            r"microscope|thermal cycler|centrifuge|spectromet|oscilloscope|multimeter|"
            r"laboratory|\blab (?:equipment|supplies|tables?|benches)|analyzer|\bph meter|hot plate|"
            r"sartorius|triple beam|"
            r"drafting table|bunsen|\bkiln|\blathe|welder|table saw|band ?saw|drill press|"
            r"transducer|\bfume hood|test kits?",
            re.I,
        ),
    ),
    (
        "facility_kitchen_hvac",
        re.compile(
            r"refrigerator|freezer|microwave|\boven\b|\bstove\b|dishwasher|food processor|"
            r"\bmixer|warmer|salad shooter|muffin machine|ice maker|\bkitchen|scrubber|\bhvac\b|"
            r"air condition|\bheater|boiler|generator|\bfans?\b|dehumidifier|floor buffer|"
            r"mop bucket|custodial",
            re.I,
        ),
    ),
    (
        "furniture",
        re.compile(
            r"\bchairs?\b|\bdesks?\b|\btables?\b|cabinet|shel(?:f|ves|ving)|bookcase|"
            r"book ?shelf|cubb(?:y|ie|ies)|locker|\bcouch|\bsofa|\bbenches\b|\bbench\b|\bstools?\b|"
            r"credenza|cubicle|workstation|charis|\bcoat racks?\b",
            re.I,
        ),
    ),
)

_EXCLUSIONS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "not_working_or_broken",
        re.compile(
            r"\bbroken\b|not working|non-?working|(?:does(?:n'?t| not)|do not) work|inoperable|"
            r"no longer works?|non-?functional|not functional|does not power|doesn'?t power|falling apart|"
            r"coming apart|unsafe|unserviceable|cracked|\bdead\b|leaks",
            re.I,
        ),
    ),
    ("for_parts_or_scrap", re.compile(r"for parts|parts only|\bscrap\b|salvage|as[- ]is parts", re.I)),
    ("hazardous_or_unsellable", re.compile(r"hazardous|asbestos|biohazard|unsellable", re.I)),
    ("obsolete_disposal", re.compile(r"via proper disposal|for disposal only|e-?waste", re.I)),
)

# Applied to the description only (not long lot text) to keep unit accessories/toys/mixed lots out.
_DESCRIPTION_ONLY: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "mixed_or_unspecified_lot",
        re.compile(r"\betc\b|\bassorted\b|\bmisc(?:ellaneous)?\b|\bvarious\b|\bmultiple\b", re.I),
    ),
    ("accessory_or_supply", re.compile(r"\bcords?\b|\bconnectors?\b|\bcases?\b|toner|cartridge", re.I)),
    ("toy_or_game", re.compile(r"children'?s|\btoys?\b|\bgames?\b", re.I)),
)

_POOR = re.compile(r"\bpoor\b|obsolete|outdated|bad shape|not great shape|worn|stained|old\b", re.I)
_FAIR = re.compile(r"\bfair\b|\bokay\b|\bok\b|average|some wear", re.I)
_WORKING = re.compile(
    r"\bgood\b|excellent|like new|brand new|new in box|\bworking\b|functional|\busable\b", re.I
)


def classify_category(text: str) -> str | None:
    """Return the first matching category for the text, or None if out of scope."""
    for category, pattern in _RULES:
        if pattern.search(text):
            return category
    return None


def classify_condition(condition: str | None) -> str:
    """working|fair|poor|unknown from the verbatim condition text (poor checked first)."""
    if not condition:
        return "unknown"
    if _POOR.search(condition):
        return "poor"
    if _FAIR.search(condition):
        return "fair"
    if _WORKING.search(condition):
        return "working"
    return "unknown"


def _first_match(
    rules: tuple[tuple[str, re.Pattern[str]], ...], text: str
) -> str | None:
    for reason, pattern in rules:
        match = pattern.search(text)
        if match:
            return f"{reason}: '{match.group(0)}'"
    return None


def find_exclusion(
    description: str | None, condition: str | None, extra_text: str | None
) -> str | None:
    """Exclusion reason: status words in any text, accessory/toy/mixed words in description."""
    short = " | ".join(t for t in (description, condition) if t)
    everything = " | ".join(t for t in (description, condition, extra_text) if t)
    return _first_match(_DESCRIPTION_ONLY, short) or _first_match(_EXCLUSIONS, everything)
