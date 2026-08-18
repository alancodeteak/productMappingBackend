from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.models.product import Product
from app.services.barcode_service import strip_barcode_version
from app.services.catalog_fields import catalog_fields
from app.services.clean_query import is_clean_product

_UNIT_TO_BASE: dict[str, tuple[str, float | None]] = {
    "G": ("g", None),
    "KG": ("kg", None),
    "ML": ("ml", None),
    "L": ("l", None),
}

_SLUG_RE = re.compile(r"[^a-z0-9]+")


@dataclass
class MappedPublishRow:
    excel_row: int
    row: dict[str, Any]


@dataclass
class SkippedPublishRow:
    excel_row: int
    barcode: str | None
    message: str


@dataclass
class PublishMappingResult:
    rows: list[MappedPublishRow] = field(default_factory=list)
    skipped: list[SkippedPublishRow] = field(default_factory=list)


def slugify(value: str) -> str:
    slug = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    return slug or "product"


def _display_name(product: Product) -> str:
    fields = catalog_fields(product)
    parts: list[str] = []
    if fields.brand:
        parts.append(fields.brand)
    if fields.product_name:
        parts.append(fields.product_name)
    elif product.name:
        parts.append(product.name.strip())
    elif product.source_name:
        parts.append(product.source_name.strip())
    name = " ".join(parts).strip()
    if fields.size and fields.unit:
        suffix = f"{fields.size}{fields.unit}"
        if suffix.upper() not in name.upper():
            name = f"{name} {suffix}".strip()
    return name or (product.name or product.source_name or "").strip()


def _barcode_digits(product: Product) -> str | None:
    raw = product.barcode or strip_barcode_version(product.original_barcode)
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    return digits or None


def _price_minor(price: float | None) -> int | None:
    if price is None:
        return None
    return int(round(price * 100))


def _base_unit_and_size(product: Product) -> tuple[str, float]:
    fields = catalog_fields(product)
    unit = (fields.unit or "").upper()
    if unit in _UNIT_TO_BASE:
        base_unit, _ = _UNIT_TO_BASE[unit]
        if fields.size:
            try:
                return base_unit, float(fields.size)
            except ValueError:
                pass
        return base_unit, 1.0
    return "each", 1.0


def map_product_to_bulk_row(product: Product) -> tuple[dict[str, Any] | None, str | None]:
    if not is_clean_product(product):
        return None, "Not a clean product"

    name = _display_name(product)
    if not name:
        return None, "Missing product name"

    barcode = _barcode_digits(product)
    if not barcode:
        return None, "Missing barcode"

    price_minor = _price_minor(product.price)
    if price_minor is None:
        return None, "Missing price"

    base_unit, unit_size = _base_unit_and_size(product)
    fields = catalog_fields(product)

    row: dict[str, Any] = {
        "name": name,
        "slug": slugify(name),
        "upc": barcode,
        "barcode": barcode,
        "baseUnit": base_unit,
        "unitSize": unit_size,
        "status": "active",
        "availability": "in_stock",
        "priceMinorPerUnit": price_minor,
    }
    if fields.brand:
        row["brandLabel"] = fields.brand.title()
    return row, None


def map_clean_products(products: list[Product]) -> PublishMappingResult:
    result = PublishMappingResult()
    for product in sorted(products, key=lambda p: p.source_row_id):
        excel_row = product.source_row_id + 1
        row, error = map_product_to_bulk_row(product)
        if row is None:
            result.skipped.append(
                SkippedPublishRow(
                    excel_row=excel_row,
                    barcode=_barcode_digits(product),
                    message=error or "Skipped",
                )
            )
            continue
        result.rows.append(MappedPublishRow(excel_row=excel_row, row=row))
    return result
