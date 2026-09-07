from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import not_, or_
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.cleaning_log import CleaningLog
from app.models.product import Product
from app.schemas.common import CleaningLogOut, ProductListOut, ProductOut
from app.services.clean_query import clean_product_filter

router = APIRouter(prefix="/api/products", tags=["products"])

CLEAN = clean_product_filter()

FILTERS = {
    "all": None,
    "clean": CLEAN,
    "leftout": not_(CLEAN),
    "duplicate": Product.record_status == "DUPLICATE",
    "review": Product.record_status == "REVIEW",
    "invalid": or_(Product.record_status == "INVALID", Product.barcode_status.in_(["INVALID", "SUSPICIOUS"])),
    "auto-approved": Product.decision == "AUTO_SAME",
    "rejected": Product.decision == "KEEP_SEPARATE",
    "kept-separate": Product.record_status == "SEPARATE",
    "missing-names": Product.name.is_(None),
    "missing-prices": Product.price.is_(None),
    "invalid-barcodes": Product.barcode_status.in_(["INVALID", "SUSPICIOUS"]),
    "exact-duplicates": Product.match_status == "EXACT_DUPLICATE",
    "possible-duplicates": Product.match_status == "POSSIBLE_DUPLICATE",
    "accepted": Product.decision.in_(["SAME_PRODUCT", "AUTO_SAME"]),
    "final": CLEAN,
}

SORTABLE = {
    "name": Product.name,
    "normalized_name": Product.normalized_name,
    "barcode": Product.barcode,
    "brand": Product.brand,
    "price": Product.price,
    "confidence_score": Product.confidence_score,
    "source_row_id": Product.source_row_id,
    "record_status": Product.record_status,
}


@router.get("", response_model=ProductListOut)
def list_products(
    job_id: str | None = None,
    q: str | None = None,
    status: str = "all",
    barcode_status: str | None = None,
    min_confidence: float | None = None,
    max_confidence: float | None = None,
    sort: str = "source_row_id",
    order: str = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> ProductListOut:
    query = db.query(Product)
    if job_id:
        query = query.filter(Product.job_id == job_id)
    filt = FILTERS.get(status)
    if status != "all" and filt is not None:
        query = query.filter(filt)
    if barcode_status:
        query = query.filter(Product.barcode_status == barcode_status)
    if min_confidence is not None:
        query = query.filter(Product.confidence_score >= min_confidence)
    if max_confidence is not None:
        query = query.filter(Product.confidence_score <= max_confidence)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Product.name.ilike(like),
                Product.normalized_name.ilike(like),
                Product.source_name.ilike(like),
                Product.barcode.ilike(like),
                Product.shop_barcode.ilike(like),
                Product.original_barcode.ilike(like),
                Product.brand.ilike(like),
            )
        )
    column = SORTABLE.get(sort, Product.source_row_id)
    query = query.order_by(column.desc() if order == "desc" else column.asc())
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return ProductListOut(items=items, total=total, page=page, page_size=page_size)


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: str, db: Session = Depends(get_db)) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.get("/{product_id}/log", response_model=list[CleaningLogOut])
def product_log(product_id: str, db: Session = Depends(get_db)) -> list[CleaningLog]:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return (
        db.query(CleaningLog)
        .filter(CleaningLog.product_id == product_id)
        .order_by(CleaningLog.created_at.asc())
        .all()
    )
