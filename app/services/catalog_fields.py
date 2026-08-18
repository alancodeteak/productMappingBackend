from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.product import Product

CANONICAL_SIZE_UNITS = {"G", "KG", "ML", "L", "MG", "PC"}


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
    if not _measurement_is_valid(full_name, size, unit):
        size = ""
        unit = ""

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


def _measurement_is_valid(name: str, size: str, unit: str) -> bool:
    if not name or not size or unit not in CANONICAL_SIZE_UNITS:
        return False
    return bool(
        re.search(
            rf"(?<![\d.]){re.escape(size)}\s*{re.escape(unit)}(?:S)?\b",
            name,
            flags=re.IGNORECASE,
        )
    )
