from __future__ import annotations

from sqlalchemy.orm import Session

from app.matching.rules import (
    DECISION_AUTO_SAME,
    MATCH_EXACT_DUPLICATE,
    MATCH_POSSIBLE_DUPLICATE,
    RECORD_STATUS_SEPARATE,
    REVIEW_PENDING,
)
from app.models.product import Product
from app.models.review import ReviewItem
from app.schemas.common import StatisticsOut
from app.services.clean_query import clean_product_filter


def compute_statistics(db: Session, job_id: str | None = None) -> StatisticsOut:
    product_q = db.query(Product)
    review_q = db.query(ReviewItem)
    if job_id:
        product_q = product_q.filter(Product.job_id == job_id)
        review_q = review_q.filter(ReviewItem.job_id == job_id)

    total = product_q.count()
    clean = product_q.filter(clean_product_filter()).count()
    exact = product_q.filter(Product.match_status == MATCH_EXACT_DUPLICATE).count()
    possible = product_q.filter(Product.match_status == MATCH_POSSIBLE_DUPLICATE).count()
    auto_approved = product_q.filter(Product.decision == DECISION_AUTO_SAME).count()
    pending_review = review_q.filter(ReviewItem.status == REVIEW_PENDING).count()
    invalid_barcodes = product_q.filter(Product.barcode_status.in_(["INVALID", "SUSPICIOUS"])).count()
    missing_names = product_q.filter((Product.name.is_(None)) | (Product.name == "")).count()
    missing_prices = product_q.filter(Product.price.is_(None)).count()
    kept_separate = product_q.filter(Product.record_status == RECORD_STATUS_SEPARATE).count()
    invalid_or_problematic = product_q.filter(
        (Product.barcode_status.in_(["INVALID", "SUSPICIOUS"])) | (Product.name.is_(None))
    ).count()

    return StatisticsOut(
        job_id=job_id,
        total_records=total,
        clean_records=clean,
        exact_duplicates=exact,
        possible_duplicates=possible,
        auto_approved=auto_approved,
        pending_review=pending_review,
        invalid_barcodes=invalid_barcodes,
        missing_names=missing_names,
        missing_prices=missing_prices,
        kept_separate=kept_separate,
        invalid_or_problematic=invalid_or_problematic,
        left_out_records=max(0, total - clean),
    )
