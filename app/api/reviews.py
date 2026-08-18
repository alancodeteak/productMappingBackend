from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.matching.rules import (
    REVIEW_APPROVED_SAME,
    REVIEW_PENDING,
    REVIEW_REJECTED_DIFFERENT,
    REVIEW_SAME_AWAITING_ORIGINAL,
    REVIEW_SKIPPED,
)
from app.models.review import ReviewItem
from app.models.suggestion import KIND_ORIGINAL_PICK, SUGGESTION_ACCEPTED, SUGGESTION_PENDING, Suggestion
from app.schemas.common import BulkIds, BulkReviewAction, ReviewAction, ReviewListOut, ReviewOriginalPick, ReviewOut

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


def _band_filter(query, band: str | None):
    if band == "high":
        return query.filter(ReviewItem.overall_score >= 90)
    if band == "medium":
        return query.filter(ReviewItem.overall_score >= 80, ReviewItem.overall_score < 90)
    if band == "low":
        return query.filter(ReviewItem.overall_score < 80)
    return query


@router.get("", response_model=ReviewListOut)
def list_reviews(
    job_id: str | None = None,
    status: str = REVIEW_PENDING,
    band: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> ReviewListOut:
    base = db.query(ReviewItem)
    if job_id:
        base = base.filter(ReviewItem.job_id == job_id)
    open_statuses = (REVIEW_PENDING, REVIEW_SAME_AWAITING_ORIGINAL)
    pending = base.filter(ReviewItem.status.in_(open_statuses)).count()
    high = base.filter(ReviewItem.status.in_(open_statuses), ReviewItem.overall_score >= 90).count()
    medium = base.filter(
        ReviewItem.status.in_(open_statuses),
        ReviewItem.overall_score >= 80,
        ReviewItem.overall_score < 90,
    ).count()
    low = base.filter(ReviewItem.status.in_(open_statuses), ReviewItem.overall_score < 80).count()

    query = _band_filter(base.filter(ReviewItem.status == status) if status else base, band)
    query = query.options(joinedload(ReviewItem.product_a), joinedload(ReviewItem.product_b))
    query = query.order_by(ReviewItem.priority.desc(), ReviewItem.overall_score.desc())
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return ReviewListOut(
        items=items,
        total=total,
        pending=pending,
        high_confidence=high,
        medium_confidence=medium,
        low_confidence=low,
    )


@router.post("/bulk")
def bulk_reviews(payload: BulkReviewAction, db: Session = Depends(get_db)) -> dict[str, int]:
    if payload.action not in {"reject", "skip"}:
        raise HTTPException(status_code=400, detail="Bulk action supports reject or skip. Same product still needs an original pick.")
    status = REVIEW_REJECTED_DIFFERENT if payload.action == "reject" else REVIEW_SKIPPED
    updated = 0
    for review_id in payload.ids:
        item = db.get(ReviewItem, review_id)
        if item is None:
            continue
        _set_review_status(item, status, payload.reviewed_by, db)
        updated += 1
    return {"updated": updated}


@router.post("/skip-all")
def skip_all_pending_reviews(job_id: str = Query(...), reviewed_by: str = "reviewer", db: Session = Depends(get_db)) -> dict[str, int]:
    """Skip every pending compare-product pair for this sheet so Filtering can move on."""
    items = (
        db.query(ReviewItem)
        .filter(
            ReviewItem.job_id == job_id,
            ReviewItem.status.in_([REVIEW_PENDING, REVIEW_SAME_AWAITING_ORIGINAL]),
        )
        .all()
    )
    updated = 0
    for item in items:
        item.status = REVIEW_SKIPPED
        item.reviewed_by = reviewed_by
        item.reviewed_at = datetime.utcnow()
        updated += 1
    db.commit()
    return {"updated": updated}


@router.post("/undo")
def undo_reviews(payload: BulkIds, db: Session = Depends(get_db)) -> dict[str, int]:
    undone = 0
    for review_id in payload.ids:
        item = db.get(ReviewItem, review_id)
        if item is None:
            continue
        item.status = REVIEW_PENDING
        item.original_product_id = None
        item.reviewed_by = None
        item.reviewed_at = None
        existing = (
            db.query(Suggestion)
            .filter(Suggestion.job_id == item.job_id, Suggestion.kind == KIND_ORIGINAL_PICK)
            .all()
        )
        for suggestion in existing:
            if (suggestion.payload or {}).get("review_id") == item.id:
                suggestion.status = SUGGESTION_PENDING
                suggestion.applied_at = None
        undone += 1
    db.commit()
    return {"undone": undone}


@router.get("/{review_id}", response_model=ReviewOut)
def get_review(review_id: str, db: Session = Depends(get_db)) -> ReviewItem:
    item = (
        db.query(ReviewItem)
        .options(joinedload(ReviewItem.product_a), joinedload(ReviewItem.product_b))
        .filter(ReviewItem.id == review_id)
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Review item not found")
    return item


def _set_review_status(item: ReviewItem, status: str, reviewed_by: str, db: Session) -> ReviewItem:
    item.status = status
    item.reviewed_by = reviewed_by
    item.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(item)
    return item


@router.post("/{review_id}/approve", response_model=ReviewOut)
def approve_review(review_id: str, payload: ReviewAction | None = None, db: Session = Depends(get_db)) -> ReviewItem:
    item = db.get(ReviewItem, review_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Review item not found")
    original_id = (payload.original_product_id if payload else None) or item.original_product_id
    if not original_id:
        raise HTTPException(status_code=400, detail="Pick which product is the original before approving")
    item.original_product_id = original_id
    _upsert_review_original_suggestion(db, item, original_id)
    return _set_review_status(item, REVIEW_APPROVED_SAME, payload.reviewed_by if payload else "reviewer", db)


@router.post("/{review_id}/original", response_model=ReviewOut)
def pick_original(review_id: str, payload: ReviewOriginalPick, db: Session = Depends(get_db)) -> ReviewItem:
    item = db.get(ReviewItem, review_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Review item not found")
    if payload.original_product_id not in {item.product_a_id, item.product_b_id}:
        raise HTTPException(status_code=400, detail="Original must be product A or product B")
    item.original_product_id = payload.original_product_id
    _upsert_review_original_suggestion(db, item, payload.original_product_id)
    return _set_review_status(item, REVIEW_APPROVED_SAME, payload.reviewed_by, db)


@router.post("/{review_id}/reject", response_model=ReviewOut)
def reject_review(review_id: str, payload: ReviewAction | None = None, db: Session = Depends(get_db)) -> ReviewItem:
    item = db.get(ReviewItem, review_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Review item not found")
    return _set_review_status(item, REVIEW_REJECTED_DIFFERENT, payload.reviewed_by if payload else "reviewer", db)


@router.post("/{review_id}/skip", response_model=ReviewOut)
def skip_review(review_id: str, payload: ReviewAction | None = None, db: Session = Depends(get_db)) -> ReviewItem:
    item = db.get(ReviewItem, review_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Review item not found")
    return _set_review_status(item, REVIEW_SKIPPED, payload.reviewed_by if payload else "reviewer", db)


def _upsert_review_original_suggestion(db: Session, item: ReviewItem, original_id: str) -> None:
    payload = {
        "review_id": item.id,
        "member_ids": [item.product_a_id, item.product_b_id],
        "original_product_id": original_id,
    }
    existing = (
        db.query(Suggestion)
        .filter(Suggestion.job_id == item.job_id, Suggestion.kind == KIND_ORIGINAL_PICK)
        .all()
    )
    match = next((s for s in existing if (s.payload or {}).get("review_id") == item.id), None)
    if match is None:
        db.add(
            Suggestion(
                job_id=item.job_id,
                kind=KIND_ORIGINAL_PICK,
                status=SUGGESTION_ACCEPTED,
                payload=payload,
            )
        )
    else:
        match.status = SUGGESTION_ACCEPTED
        match.payload = payload
    db.flush()
