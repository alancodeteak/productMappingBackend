from __future__ import annotations

from sqlalchemy import and_, func, or_
from sqlalchemy.sql.elements import ColumnElement

from app.matching.rules import (
    DECISION_AUTO_SAME,
    DECISION_SAME_PRODUCT,
    MATCH_EXACT_DUPLICATE,
    RECORD_STATUS_ACTIVE,
)
from app.models.product import Product


def is_plain_ok_product(product: Product) -> bool:
    """Normal catalog row: has a name, price, and a 12/13-digit barcode with no :n update mark."""
    name = (product.source_name or product.name or "").strip()
    if not name or product.record_status in {"DUPLICATE", "MERGED", "INVALID"}:
        return False
    if product.price is None:
        return False
    if product.match_status == MATCH_EXACT_DUPLICATE:
        return False
    if product.barcode_version is not None:
        return False
    if product.barcode_has_mixed:
        return False
    if not product.barcode or len(product.barcode) not in {12, 13}:
        return False
    if product.barcode_status in {"MISSING", "INVALID"}:
        return False
    return True


def has_required_listing_fields(product: Product) -> bool:
    """Clean/download listing needs name, price, and product code (barcode)."""
    name = (product.name or product.source_name or "").strip()
    if not name:
        return False
    if product.price is None:
        return False
    code = (product.barcode or product.original_barcode or "").strip()
    if not code:
        return False
    return True


def is_clean_product(product: Product) -> bool:
    """True if this row belongs on the downloadable clean list."""
    if product.record_status in {"DUPLICATE", "MERGED", "INVALID"}:
        return False
    if not has_required_listing_fields(product):
        return False
    if product.match_status == MATCH_EXACT_DUPLICATE and product.decision not in {
        DECISION_SAME_PRODUCT,
        DECISION_AUTO_SAME,
    }:
        return False
    if product.record_status == RECORD_STATUS_ACTIVE:
        return True
    return is_plain_ok_product(product)


def clean_product_filter() -> ColumnElement[bool]:
    has_name = and_(
        or_(
            and_(Product.name.isnot(None), Product.name != ""),
            and_(Product.source_name.isnot(None), Product.source_name != ""),
        )
    )
    has_price = Product.price.isnot(None)
    has_product_id = or_(
        and_(Product.barcode.isnot(None), Product.barcode != ""),
        and_(Product.original_barcode.isnot(None), Product.original_barcode != ""),
    )
    required = and_(has_name, has_price, has_product_id)
    not_copy = or_(
        Product.match_status.is_(None),
        Product.match_status != MATCH_EXACT_DUPLICATE,
        Product.decision.in_([DECISION_SAME_PRODUCT, DECISION_AUTO_SAME]),
    )
    active = and_(
        Product.record_status == RECORD_STATUS_ACTIVE,
        required,
        not_copy,
    )
    plain_ok = and_(
        required,
        Product.record_status.notin_(["DUPLICATE", "MERGED", "INVALID"]),
        not_copy,
        Product.barcode_version.is_(None),
        Product.barcode_has_mixed.is_(False),
        Product.barcode.isnot(None),
        func.length(Product.barcode).in_([12, 13]),
        Product.barcode_status.notin_(["MISSING", "INVALID"]),
    )
    return or_(active, plain_ok)
