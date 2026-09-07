from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from app.config import EXPORTS_DIR
from app.matching.rules import (
    MATCH_EXACT_DUPLICATE,
    RECORD_STATUS_DUPLICATE,
    RECORD_STATUS_INVALID,
    RECORD_STATUS_SEPARATE,
)
from app.models.cleaning_log import CleaningLog
from app.models.product import Product
from app.models.review import ReviewItem
from app.services.barcode_service import derive_shop_barcode, strip_barcode_version
from app.services.catalog_fields import catalog_fields
from app.services.clean_query import is_clean_product
from app.services.statistics_service import compute_statistics

PRODUCT_COLUMNS = [
    "id",
    "source_row_id",
    "name",
    "normalized_name",
    "barcode",
    "shop_barcode",
    "original_barcode",
    "barcode_status",
    "brand",
    "normalized_brand",
    "category",
    "variant",
    "flavor",
    "size",
    "unit",
    "packaging",
    "price",
    "cleaning_status",
    "match_status",
    "confidence_score",
    "decision",
    "duplicate_group_id",
    "duplicate_reason",
    "record_status",
]


def _product_rows(products: list[Product]) -> pd.DataFrame:
    rows = []
    for p in products:
        rows.append({col: getattr(p, col) for col in PRODUCT_COLUMNS})
    return pd.DataFrame(rows, columns=PRODUCT_COLUMNS)


def build_export_frames(db: Session, job_id: str) -> dict[str, pd.DataFrame]:
    products = db.query(Product).filter(Product.job_id == job_id).all()
    reviews = db.query(ReviewItem).filter(ReviewItem.job_id == job_id).all()
    logs = db.query(CleaningLog).filter(CleaningLog.job_id == job_id).all()
    stats = compute_statistics(db, job_id)

    clean = [p for p in products if is_clean_product(p)]
    exact = [p for p in products if p.match_status == MATCH_EXACT_DUPLICATE or (p.record_status == RECORD_STATUS_DUPLICATE and p.duplicate_reason == MATCH_EXACT_DUPLICATE)]
    invalid = [p for p in products if p.record_status == RECORD_STATUS_INVALID or p.barcode_status in {"INVALID", "SUSPICIOUS"} or not p.name]
    separate = [p for p in products if p.record_status == RECORD_STATUS_SEPARATE]

    review_rows = []
    for item in reviews:
        review_rows.append(
            {
                "review_id": item.id,
                "status": item.status,
                "overall_score": item.overall_score,
                "recommendation": item.recommendation,
                "reason": item.reason,
                "name_score": item.name_score,
                "brand_match": item.brand_match,
                "size_match": item.size_match,
                "variant_match": item.variant_match,
                "packaging_match": item.packaging_match,
                "barcode_match": item.barcode_match,
                "product_a_id": item.product_a_id,
                "product_b_id": item.product_b_id,
                "reviewed_by": item.reviewed_by,
                "reviewed_at": item.reviewed_at,
            }
        )

    log_rows = [
        {
            "product_id": log.product_id,
            "field": log.field,
            "original": log.original,
            "cleaned": log.cleaned,
            "changes": "; ".join(log.changes or []),
        }
        for log in logs
    ]

    stats_rows = [{"metric": key, "value": value} for key, value in stats.model_dump().items()]

    return {
        "clean_products": _product_rows(clean),
        "exact_duplicates": _product_rows(exact),
        "review_queue": pd.DataFrame(review_rows),
        "invalid_data": _product_rows(invalid),
        "kept_separate": _product_rows(separate),
        "normalization_log": pd.DataFrame(log_rows),
        "statistics": pd.DataFrame(stats_rows),
    }


def write_workbook(db: Session, job_id: str) -> Path:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = EXPORTS_DIR / f"{job_id}_cleaned_products.xlsx"
    frames = build_export_frames(db, job_id)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet, frame in frames.items():
            export_frame = frame if not frame.empty else pd.DataFrame({"notice": ["No rows"]})
            export_frame.to_excel(writer, sheet_name=sheet[:31], index=False)
    return path


def write_clean_list(db: Session, job_id: str) -> Path:
    products = db.query(Product).filter(Product.job_id == job_id).all()
    rows = []
    for product in sorted((p for p in products if is_clean_product(p)), key=lambda p: p.source_row_id):
        fields = catalog_fields(product)
        rows.append(
            {
                "Excel row": product.source_row_id + 1,
                "Brand": fields.brand,
                "Product Name": fields.product_name,
                "Barcode": product.barcode or strip_barcode_version(product.original_barcode),
                "Shop barcode": product.shop_barcode
                or derive_shop_barcode(product.original_barcode, product.barcode_version),
                "Size": fields.size,
                "Unit": fields.unit,
                "Price": product.price,
            }
        )
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = EXPORTS_DIR / f"{job_id}_clean_list.xlsx"
    frame = pd.DataFrame(rows) if rows else pd.DataFrame({"notice": ["No clean products yet"]})
    frame.to_excel(path, index=False)
    return path


def write_sheet(db: Session, job_id: str, sheet: str) -> Path:
    frames = build_export_frames(db, job_id)
    if sheet not in frames:
        raise KeyError(sheet)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = EXPORTS_DIR / f"{job_id}_{sheet}.xlsx"
    frame = frames[sheet]
    export_frame = frame if not frame.empty else pd.DataFrame({"notice": ["No rows"]})
    export_frame.to_excel(path, index=False)
    return path
