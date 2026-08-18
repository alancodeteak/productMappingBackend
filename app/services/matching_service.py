from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session

from app.matching.candidate_generator import generate_candidate_pairs
from app.matching.rules import (
    DECISION_AUTO_SAME,
    DECISION_KEEP_SEPARATE,
    DECISION_REVIEW,
    MATCH_AUTO_SAME,
    MATCH_EXACT_DUPLICATE,
    MATCH_KEEP_SEPARATE,
    MATCH_POSSIBLE_DUPLICATE,
    MATCH_SAME_BARCODE_DIFFERENT_NAME,
    RECOMMENDATION_REVIEW,
    RECOMMENDATION_SAME,
    RECOMMENDATION_SEPARATE,
    RECORD_STATUS_ACTIVE,
    RECORD_STATUS_DUPLICATE,
    RECORD_STATUS_REVIEW,
    RECORD_STATUS_SEPARATE,
    REVIEW_PENDING,
)
from app.models.product import Product
from app.models.review import ReviewItem
from app.services.scoring_service import score_pair


def detect_exact_duplicates(products: list[Product]) -> None:
    groups: dict[tuple[str, str], list[Product]] = defaultdict(list)
    for product in products:
        if product.normalized_name and product.barcode:
            groups[(product.normalized_name, product.barcode)].append(product)

    for group in groups.values():
        if len(group) < 2:
            continue
        group_id = str(uuid.uuid4())
        for product in group:
            product.duplicate_group_id = group_id
            product.duplicate_reason = MATCH_EXACT_DUPLICATE
            product.duplicate_confidence = 100.0
            product.match_status = MATCH_EXACT_DUPLICATE
            product.confidence_score = 100.0
            product.record_status = RECORD_STATUS_ACTIVE


def detect_same_barcode_different_name(products: list[Product]) -> list[tuple[Product, Product]]:
    by_barcode: dict[str, list[Product]] = defaultdict(list)
    for product in products:
        if product.barcode:
            by_barcode[product.barcode].append(product)

    pairs: list[tuple[Product, Product]] = []
    for group in by_barcode.values():
        names = {p.normalized_name for p in group}
        if len(names) < 2:
            continue
        for i, left in enumerate(group):
            for right in group[i + 1 :]:
                if left.normalized_name != right.normalized_name:
                    pairs.append((left, right))
    return pairs


def run_matching(db: Session, products: list[Product], settings: dict[str, Any]) -> None:
    detect_exact_duplicates(products)
    exact_ids = {
        p.id
        for p in products
        if p.match_status == MATCH_EXACT_DUPLICATE
    }

    barcode_conflict_pairs = detect_same_barcode_different_name(products)
    scored_keys: set[tuple[str, str]] = set()

    def pair_key(a: Product, b: Product) -> tuple[str, str]:
        return (a.id, b.id) if a.id < b.id else (b.id, a.id)

    def add_review(a: Product, b: Product, result) -> None:
        key = pair_key(a, b)
        if key in scored_keys:
            return
        scored_keys.add(key)
        item = ReviewItem(
            job_id=a.job_id,
            product_a_id=a.id,
            product_b_id=b.id,
            name_score=result.name_score,
            brand_match=result.brand_match,
            size_match=result.size_match,
            variant_match=result.variant_match,
            packaging_match=result.packaging_match,
            barcode_match=result.barcode_match,
            overall_score=result.overall_score,
            recommendation=result.recommendation,
            reason=result.reason,
            reasons=result.reasons,
            status=REVIEW_PENDING,
            priority=result.priority,
        )
        db.add(item)

    for a, b in barcode_conflict_pairs:
        result = score_pair(a, b, settings)
        result.match_status = MATCH_SAME_BARCODE_DIFFERENT_NAME
        result.recommendation = RECOMMENDATION_REVIEW
        result.priority = max(result.priority, 100)
        add_review(a, b, result)
        for product in (a, b):
            if product.id in exact_ids:
                continue
            product.match_status = MATCH_SAME_BARCODE_DIFFERENT_NAME
            product.record_status = RECORD_STATUS_REVIEW
            product.confidence_score = result.overall_score
            product.decision = DECISION_REVIEW

    pairs = generate_candidate_pairs(
        products,
        max_block_size=int(settings.get("max_block_size", 150)),
        prefix_len=int(settings.get("name_prefix_length", 8)),
    )

    auto_threshold = float(settings.get("auto_merge_threshold", 95))

    for a, b in pairs:
        if a.id in exact_ids and b.id in exact_ids and a.duplicate_group_id == b.duplicate_group_id:
            continue
        result = score_pair(a, b, settings)
        if result.recommendation == RECOMMENDATION_SEPARATE:
            for product in (a, b):
                if product.match_status is None:
                    product.match_status = MATCH_KEEP_SEPARATE
                    product.decision = DECISION_KEEP_SEPARATE
                    product.record_status = RECORD_STATUS_SEPARATE
                    product.confidence_score = result.overall_score
            continue

        if result.recommendation == RECOMMENDATION_SAME and result.overall_score >= auto_threshold:
            group_id = a.duplicate_group_id or b.duplicate_group_id or str(uuid.uuid4())
            for index, product in enumerate((a, b)):
                product.duplicate_group_id = group_id
                product.duplicate_reason = MATCH_AUTO_SAME
                product.duplicate_confidence = result.overall_score
                product.match_status = MATCH_AUTO_SAME
                product.confidence_score = result.overall_score
                product.decision = DECISION_AUTO_SAME
                if product.record_status == RECORD_STATUS_ACTIVE and index == 1:
                    product.record_status = RECORD_STATUS_DUPLICATE
            continue

        add_review(a, b, result)
        for product in (a, b):
            if product.id in exact_ids:
                continue
            if product.record_status == RECORD_STATUS_DUPLICATE:
                continue
            product.match_status = product.match_status or MATCH_POSSIBLE_DUPLICATE
            product.record_status = RECORD_STATUS_REVIEW
            product.confidence_score = max(product.confidence_score or 0, result.overall_score)
            product.decision = DECISION_REVIEW
