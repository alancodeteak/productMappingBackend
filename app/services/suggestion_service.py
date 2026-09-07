from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.matching.rules import (
    RECORD_STATUS_ACTIVE,
    RECORD_STATUS_DUPLICATE,
    RECORD_STATUS_INVALID,
    RECORD_STATUS_MERGED,
    RECORD_STATUS_SEPARATE,
)
from app.models.cleaning_log import CleaningLog
from app.models.product import Product
from app.models.review import ReviewItem
from app.models.suggestion import (
    KIND_BARCODE_DIFF,
    KIND_BARCODE_VERSION,
    KIND_BRAND,
    KIND_LEADING_SYMBOL,
    KIND_ORIGINAL_PICK,
    KIND_UNIDENTIFIED,
    KIND_UNIT,
    SUGGESTION_ACCEPTED,
    SUGGESTION_APPLIED,
    SUGGESTION_PENDING,
    SUGGESTION_REJECTED,
    VISIBLE_KINDS,
    Suggestion,
)


def update_suggestion(db: Session, suggestion: Suggestion, status: str, payload_updates: dict[str, Any] | None = None) -> Suggestion:
    if status not in {SUGGESTION_ACCEPTED, SUGGESTION_REJECTED, SUGGESTION_PENDING}:
        raise ValueError("Invalid suggestion status")
    suggestion.status = status
    if payload_updates:
        merged = dict(suggestion.payload or {})
        merged.update(payload_updates)
        suggestion.payload = merged
    db.commit()
    db.refresh(suggestion)
    return suggestion


def suggestion_summary(db: Session, job_id: str) -> dict[str, int]:
    rows = [s for s in db.query(Suggestion).filter(Suggestion.job_id == job_id).all() if s.kind in VISIBLE_KINDS]
    pending = sum(1 for s in rows if s.status == SUGGESTION_PENDING)
    accepted = sum(1 for s in rows if s.status == SUGGESTION_ACCEPTED)
    rejected = sum(1 for s in rows if s.status == SUGGESTION_REJECTED)
    applied = sum(1 for s in rows if s.status == SUGGESTION_APPLIED)
    reviews_pending = (
        db.query(ReviewItem)
        .filter(ReviewItem.job_id == job_id, ReviewItem.status == "PENDING")
        .count()
    )
    reviews_done = (
        db.query(ReviewItem)
        .filter(
            ReviewItem.job_id == job_id,
            ReviewItem.status.notin_(["PENDING", "SAME_AWAITING_ORIGINAL"]),
        )
        .count()
    )
    to_go = pending + reviews_pending
    completed = accepted + rejected + applied + reviews_done
    return {
        "pending": pending,
        "accepted": accepted,
        "rejected": rejected,
        "applied": applied,
        "total": len(rows),
        "reviews_pending": reviews_pending,
        "reviews_done": reviews_done,
        "completed": completed,
        "to_go": to_go,
    }


def undo_suggestions(db: Session, suggestion_ids: list[str]) -> dict[str, int]:
    items = [db.get(Suggestion, suggestion_id) for suggestion_id in suggestion_ids]
    items = [item for item in items if item is not None]
    job_ids = {item.job_id for item in items}
    products = {
        p.id: p
        for p in db.query(Product).filter(Product.job_id.in_(job_ids)).all()
    } if job_ids else {}
    undone = 0
    for item in items:
        payload = dict(item.payload or {})
        if item.status == SUGGESTION_APPLIED:
            _undo_applied(db, item, products, payload)
        item.status = SUGGESTION_PENDING
        item.applied_at = None
        undone += 1
    db.commit()
    return {"undone": undone}


def _undo_applied(db: Session, item: Suggestion, products: dict[str, Product], payload: dict[str, Any]) -> None:
    if item.kind in {KIND_ORIGINAL_PICK, KIND_BARCODE_DIFF, KIND_BARCODE_VERSION}:
        member_ids = payload.get("member_ids") or []
        for pid in member_ids:
            product = products.get(pid)
            if not product:
                continue
            product.record_status = RECORD_STATUS_ACTIVE
            if product.decision == "SAME_PRODUCT":
                product.decision = None
            if product.match_status == "EXACT_DUPLICATE":
                product.record_status = RECORD_STATUS_ACTIVE
        original_id = payload.get("original_product_id")
        original = products.get(original_id or "")
        if original:
            log = (
                db.query(CleaningLog)
                .filter(CleaningLog.product_id == original.id, CleaningLog.field == "barcode")
                .order_by(CleaningLog.created_at.desc())
                .first()
            )
            if log and log.original:
                original.original_barcode = log.original
                from app.services.barcode_service import derive_shop_barcode, parse_barcode_version

                original.barcode_version = parse_barcode_version(log.original)
                original.shop_barcode = derive_shop_barcode(log.original, original.barcode_version)
    elif item.kind == KIND_UNIDENTIFIED:
        product = products.get(item.target_product_id or "")
        if product:
            product.record_status = RECORD_STATUS_SEPARATE
            if product.decision == "LEFT_OUT":
                product.decision = None
    elif item.kind == KIND_LEADING_SYMBOL:
        product = products.get(item.target_product_id or "")
        if product:
            product.name = payload.get("original_name")
            product.normalized_name = payload.get("original_normalized_name")
            product.source_name = payload.get("original_name")


def apply_accepted(db: Session, job_id: str) -> dict[str, int]:
    suggestions = (
        db.query(Suggestion)
        .filter(
            Suggestion.job_id == job_id,
            Suggestion.status.in_([SUGGESTION_ACCEPTED, SUGGESTION_REJECTED]),
        )
        .all()
    )
    products = {p.id: p for p in db.query(Product).filter(Product.job_id == job_id).all()}
    applied = 0

    for item in suggestions:
        payload = dict(item.payload or {})
        if item.kind == KIND_UNIDENTIFIED:
            product = products.get(item.target_product_id or "")
            if not product:
                continue
            if item.status == SUGGESTION_ACCEPTED:
                product.record_status = RECORD_STATUS_ACTIVE
            else:
                # Leave out of clean list after filtering Remove.
                product.record_status = RECORD_STATUS_INVALID
                product.decision = "LEFT_OUT"
            applied += 1
            item.status = SUGGESTION_APPLIED
            item.applied_at = datetime.utcnow()
            continue
        if item.status != SUGGESTION_ACCEPTED:
            continue
        if item.kind in {KIND_ORIGINAL_PICK, KIND_BARCODE_DIFF, KIND_BARCODE_VERSION}:
            member_ids = payload.get("member_ids") or []
            members = [products[pid] for pid in member_ids if pid in products]
            original_id = payload.get("original_product_id")
            if not original_id and item.kind == KIND_BARCODE_VERSION:
                old_ids = payload.get("old_product_ids") or []
                original_id = next((pid for pid in old_ids if pid in products), None)
                if not original_id and members:
                    original_id = members[0].id
            if not original_id or original_id not in products or not members:
                continue
            _apply_original_group(db, products[original_id], members)
            applied += 1
        elif item.kind == KIND_UNIT:
            product_ids = payload.get("member_ids") or (
                [item.target_product_id] if item.target_product_id else []
            )
            changed = 0
            for product_id in product_ids:
                product = products.get(product_id)
                if not product:
                    continue
                product.size = payload.get("size") or product.size
                product.unit = payload.get("unit") or product.unit
                changed += 1
            if changed:
                applied += 1
        elif item.kind == KIND_BRAND:
            brand = payload.get("brand")
            for pid in payload.get("member_ids") or []:
                product = products.get(pid)
                if product and brand:
                    product.brand = brand
                    product.normalized_brand = brand
            applied += 1
        elif item.kind == KIND_LEADING_SYMBOL:
            product = products.get(item.target_product_id or "")
            cleaned_name = payload.get("cleaned_name")
            if product and cleaned_name:
                db.add(
                    CleaningLog(
                        job_id=product.job_id,
                        product_id=product.id,
                        field="name",
                        original=product.name,
                        cleaned=cleaned_name,
                        changes=["Removed leading symbols"],
                    )
                )
                product.name = cleaned_name
                product.normalized_name = cleaned_name.upper()
                product.source_name = cleaned_name
                applied += 1
        item.status = SUGGESTION_APPLIED
        item.applied_at = datetime.utcnow()

    _apply_review_originals(db, job_id, products)
    db.commit()
    return {"applied": applied}


def _apply_original_group(db: Session, original: Product, members: list[Product]) -> None:
    original.record_status = RECORD_STATUS_ACTIVE
    original.decision = "SAME_PRODUCT"
    group_id = original.duplicate_group_id or original.id
    original.duplicate_group_id = group_id

    versioned = [p for p in members if p.barcode_version is not None]
    if versioned:
        newest = max(versioned, key=lambda p: p.barcode_version or 0)
        if newest.barcode_version and (original.barcode_version or 0) < newest.barcode_version:
            old_version = original.barcode_version
            db.add(
                CleaningLog(
                    job_id=original.job_id,
                    product_id=original.id,
                    field="barcode",
                    original=original.original_barcode or original.barcode,
                    cleaned=newest.barcode,
                    changes=[f":{old_version or 1} → :{newest.barcode_version} updated barcode"],
                )
            )
            original.barcode = newest.barcode
            original.barcode_version = newest.barcode_version
            original.original_barcode = newest.original_barcode or original.original_barcode
            original.shop_barcode = newest.shop_barcode or original.shop_barcode

    for product in members:
        if product.id == original.id:
            continue
        product.duplicate_group_id = group_id
        product.decision = "SAME_PRODUCT"
        product.record_status = RECORD_STATUS_MERGED if product.record_status != RECORD_STATUS_DUPLICATE else RECORD_STATUS_DUPLICATE
        if product.match_status == "EXACT_DUPLICATE":
            product.record_status = RECORD_STATUS_DUPLICATE


def _apply_review_originals(db: Session, job_id: str, products: dict[str, Product]) -> None:
    reviews = (
        db.query(ReviewItem)
        .filter(ReviewItem.job_id == job_id, ReviewItem.status == "APPROVED_SAME")
        .all()
    )
    for item in reviews:
        original_id = item.original_product_id
        if not original_id:
            continue
        original = products.get(original_id)
        other_id = item.product_b_id if original_id == item.product_a_id else item.product_a_id
        other = products.get(other_id)
        if not original:
            continue
        members = [p for p in (original, other) if p]
        _apply_original_group(db, original, members)
