from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.models.product import Product
from app.services.barcode_service import derive_shop_barcode, strip_barcode_version
from app.services.catalog_fields import catalog_fields
from app.services.clean_query import is_clean_product

# Shelf/pack price stays as priceMinorPerUnit (not divided by size).
# Size/Unit from Excel are sent as baseUnit + unitSize so admin Mapper
# can show Qty/Unit (e.g. 60 + g for "60G").
_PACK_BASE_UNIT = "each"
_PACK_UNIT_SIZE = 1.0
_UNIT_TO_CATALOG = {
    "G": "g",
    "KG": "kg",
    "ML": "ml",
    "L": "l",
    "MG": "g",
    "PC": "each",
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


def _shop_barcode(product: Product) -> str | None:
    if product.shop_barcode:
        text = product.shop_barcode.strip()
        return text or None
    return derive_shop_barcode(product.original_barcode, product.barcode_version)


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


def _catalog_measure(size: str | None, unit: str | None) -> tuple[str, float]:
    """Map Excel Size/Unit (e.g. 60 + G) to catalog baseUnit + unitSize."""
    if not size or not unit:
        return _PACK_BASE_UNIT, _PACK_UNIT_SIZE
    catalog_unit = _UNIT_TO_CATALOG.get(unit.upper())
    if not catalog_unit:
        return _PACK_BASE_UNIT, _PACK_UNIT_SIZE
    try:
        size_n = float(size)
    except ValueError:
        return _PACK_BASE_UNIT, _PACK_UNIT_SIZE
    if size_n <= 0:
        return _PACK_BASE_UNIT, _PACK_UNIT_SIZE
    if unit.upper() == "MG":
        size_n = size_n / 1000.0
    return catalog_unit, size_n


_SIZE_IN_NAME_RE = re.compile(
    r"(?P<size>\d+(?:\.\d+)?)\s*(?P<unit>KG|G|GM|GMS|ML|L|LTR|PC|PCS)\b",
    re.IGNORECASE,
)


def _measure_from_name(name: str) -> tuple[str, float] | None:
    m = _SIZE_IN_NAME_RE.search(name or "")
    if not m:
        return None
    unit_raw = m.group("unit").upper()
    if unit_raw in {"GM", "GMS"}:
        unit_raw = "G"
    if unit_raw in {"LTR"}:
        unit_raw = "L"
    if unit_raw in {"PCS"}:
        unit_raw = "PC"
    try:
        size_n = float(m.group("size"))
    except ValueError:
        return None
    if size_n <= 0:
        return None
    return _catalog_measure(str(size_n), unit_raw)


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
    if price_minor <= 0:
        return None, "Price must be greater than 0"

    fields = catalog_fields(product)
    # Prefer cleaned Size/Unit columns; fall back to raw product fields, then name.
    base_unit, unit_size = _catalog_measure(fields.size, fields.unit)
    if base_unit == _PACK_BASE_UNIT and unit_size == _PACK_UNIT_SIZE:
        base_unit, unit_size = _catalog_measure(product.size, product.unit)
    if base_unit == _PACK_BASE_UNIT and unit_size == _PACK_UNIT_SIZE:
        from_name = _measure_from_name(name) or _measure_from_name(
            product.name or product.source_name or ""
        )
        if from_name:
            base_unit, unit_size = from_name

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
        "offerPriceMinorPerUnit": price_minor,
        "description": name,
    }
    if fields.brand:
        row["brandLabel"] = fields.brand.title()
    if product.category:
        row["categoryLabel"] = product.category.title()
    shop_barcode = _shop_barcode(product)
    if shop_barcode:
        row["shopBarcode"] = shop_barcode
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
