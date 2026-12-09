"""Category for a demand line, reusing the inventory keyword rules without force-fitting.

Only equipment-purchase lines (E-Rate "Internal Connections", unit "Each") are run through
classify.classify_category. Maintenance, managed-service, circuit and cabling lines are
"other": they are not comparable to inventory items.
"""

from __future__ import annotations

from .classify import classify_category

EQUIPMENT_SERVICE_TYPES = frozenset({"Internal Connections"})
EQUIPMENT_UNIT = "Each"
OTHER = "other"


def classify_line(service_type: str, function: str, unit: str | None) -> tuple[str, bool]:
    """Return (category, inventory_comparable)."""
    if service_type in EQUIPMENT_SERVICE_TYPES and unit == EQUIPMENT_UNIT:
        category = classify_category(function)
        if category is not None:
            return category, True
    return OTHER, False
