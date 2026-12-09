"""Deterministic device-type and brand classification shared by supply and demand rows.

Precision over recall: a description that matches no rule is `other_unclassified`
and never matches anything. Rule order matters (first hit wins).
"""

import re

UNCLASSIFIED = "other_unclassified"

# (device_type, regex). Specific patterns precede generic ones, e.g. a
# "Chromebook cart" is a cart, not a Chromebook.
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern, re.IGNORECASE))
    for name, pattern in (
        ("charging_cart", r"\bcart\b"),
        ("voip_phone", r"voip|ip phones?"),
        ("wireless_access_point", r"access points?|\bwaps?\b|aironet"),
        ("network_switch", r"\bswitch(es)?\b"),
        ("router", r"\brouters?\b"),
        ("firewall", r"firewall"),
        ("computer_mixed", r"desktop.*laptop|laptop.*desktop"),
        ("chromebook", r"chromebook"),
        ("laptop", r"laptop|notebook"),
        ("desktop", r"desktop"),
        ("tablet", r"tablets?|ipad"),
        ("printer", r"printer"),
        ("projector", r"projector"),
        ("display", r"televisions?|\btvs?\b|monitor|interactive (board|display)|smart ?board"),
        ("desk", r"\bdesks?\b"),
        ("chair", r"\bchairs?\b"),
        ("table", r"\btables?\b"),
        ("shelving", r"shelv|bookcase|bookshel"),
    )
)

_BRANDS: tuple[str, ...] = (
    "cisco", "meraki", "aruba", "ubiquiti", "ruckus", "extreme", "fortinet",
    "juniper", "aerohive", "zyxel", "watchguard", "hewlett", "hp", "dell", "lenovo",
)


def device_type(description: str) -> str:
    for name, pattern in _RULES:
        if pattern.search(description):
            return name
    return UNCLASSIFIED


def brand_of(description: str) -> str | None:
    lowered = description.lower()
    for brand in _BRANDS:
        if re.search(rf"\b{brand}\b", lowered):
            return brand
    return None
