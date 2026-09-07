from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.product import Product

CANONICAL_SIZE_UNITS = {"G", "KG", "ML", "L", "MG", "PC"}

_COMBINED_UNIT_RE = re.compile(
    r"^\s*(?P<size>\d+(?:\.\d+)?)\s*(?P<unit>G|KG|ML|L|MG|PC)S?\s*$",
    re.IGNORECASE,
)


def parse_combined_size_unit(raw: str | None) -> tuple[str | None, str | None]:
    """Split values like '60G' / '60 G' / '500ml' into (size, unit)."""
    if not raw:
        return None, None
    m = _COMBINED_UNIT_RE.match(str(raw).strip())
    if not m:
        return None, None
    return m.group("size"), m.group("unit").upper()


@dataclass(frozen=True)
class CatalogFields:
    brand: str | None
    product_name: str | None
    size: str | None
    unit: str | None


def catalog_fields(product: Product) -> CatalogFields:
    """Return strict final-list fields without trusting malformed column mappings."""
    full_name = (product.name or product.normalized_name or product.source_name or "").strip()
    normalized_full = full_name.upper()

    configured_brand = (product.normalized_brand or product.brand or "").strip()
    brand = configured_brand if configured_brand and configured_brand.upper() != normalized_full else None
    if not brand and full_name:
        first = full_name.split()[0].strip(".,;:|/\\-_()[]{}")
        brand = first if first and first.isalpha() else None

    size = (product.size or "").strip()
    unit = (product.unit or "").strip().upper()

    # Recover when Unit column still holds a combined value like "60G".
    if unit and unit not in CANONICAL_SIZE_UNITS:
        parsed_size, parsed_unit = parse_combined_size_unit(unit)
        if parsed_size and parsed_unit:
            size = size or parsed_size
            unit = parsed_unit

    if size and size.upper() not in CANONICAL_SIZE_UNITS:
        # Size may itself be "60G" if columns were swapped.
        parsed_size, parsed_unit = parse_combined_size_unit(size)
        if parsed_size and parsed_unit:
            size = parsed_size
            if not unit or unit not in CANONICAL_SIZE_UNITS:
                unit = parsed_unit

    # Keep numeric size + canonical unit even when not repeated in the name
    # (Excel often stores Size/Unit in separate columns after splitting "60G").
    if size and unit in CANONICAL_SIZE_UNITS:
        try:
            if float(size) <= 0:
                size, unit = "", ""
        except ValueError:
            size, unit = "", ""
    else:
        size, unit = "", ""

    product_name = full_name
    if brand:
        product_name = re.sub(
            rf"^\s*{re.escape(brand)}(?:\s+|[-–—:]\s*)",
            "",
            product_name,
            count=1,
            flags=re.IGNORECASE,
        )
    if size and unit:
        product_name = re.sub(
            rf"(?<![\d.]){re.escape(size)}\s*{re.escape(unit)}(?:S)?\b",
            " ",
            product_name,
            flags=re.IGNORECASE,
        )
    product_name = re.sub(r"\s+", " ", product_name).strip(" .,-–—:;/\\|")

    return CatalogFields(
        brand=brand.upper() if brand else None,
        product_name=product_name or None,
        size=size or None,
        unit=unit or None,
    )
