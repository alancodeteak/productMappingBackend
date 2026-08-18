from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.matching.fuzzy_matcher import name_similarity
from app.matching.rules import (
    BARCODE_VALID,
    MATCH_KEEP_SEPARATE,
    MATCH_POSSIBLE_DUPLICATE,
    MATCH_SAME_BARCODE_DIFFERENT_NAME,
    RECOMMENDATION_REVIEW,
    RECOMMENDATION_SAME,
    RECOMMENDATION_SEPARATE,
)
from app.models.product import Product


@dataclass
class ScoreResult:
    name_score: float
    brand_match: float
    size_match: float
    variant_match: float
    packaging_match: float
    barcode_match: float
    overall_score: float
    recommendation: str
    match_status: str
    reason: str
    reasons: list[dict[str, Any]]
    priority: int


def _binary_or_partial(a: str | None, b: str | None) -> float:
    if a and b:
        return 1.0 if a == b else 0.0
    return 0.5


def _size_score(a: Product, b: Product) -> float:
    if a.size and b.size:
        if a.size == b.size and (not a.unit or not b.unit or a.unit == b.unit):
            return 1.0
        return 0.0
    return 0.5


def _barcode_score(a: Product, b: Product) -> float:
    if a.barcode and b.barcode:
        return 1.0 if a.barcode == b.barcode else 0.0
    if not a.barcode and not b.barcode:
        return 0.4
    return 0.2


def score_pair(a: Product, b: Product, settings: dict[str, Any]) -> ScoreResult:
    weights: dict[str, float] = dict(settings.get("weights") or {})
    total_weight = sum(weights.values()) or 100.0
    auto_threshold = float(settings.get("auto_merge_threshold", 95))
    review_threshold = float(settings.get("review_threshold", 80))

    name_score = name_similarity(a.normalized_name, b.normalized_name)
    brand_match = _binary_or_partial(a.normalized_brand, b.normalized_brand)
    size_match = _size_score(a, b)
    variant_match = _binary_or_partial(a.variant or a.flavor, b.variant or b.flavor)
    packaging_match = _binary_or_partial(a.packaging, b.packaging)
    barcode_match = _barcode_score(a, b)

    components = {
        "name": name_score,
        "brand": brand_match,
        "size": size_match,
        "variant": variant_match,
        "packaging": packaging_match,
        "barcode": barcode_match,
    }
    overall = 100.0 * sum(components[k] * weights.get(k, 0) for k in components) / total_weight

    same_barcode = bool(a.barcode and b.barcode and a.barcode == b.barcode)
    different_barcode = bool(a.barcode and b.barcode and a.barcode != b.barcode)
    missing_barcode = not a.barcode or not b.barcode
    different_size = size_match == 0.0
    high_name = name_score >= 0.85
    force_review = False
    match_status = MATCH_POSSIBLE_DUPLICATE
    reason_code = "SIMILAR_NAME"
    priority = 0

    if same_barcode and high_name:
        overall = max(overall, 96.0)
        reason_code = "SAME_BARCODE_SIMILAR_NAME"
        priority = 10
    elif same_barcode and not high_name:
        overall = min(max(overall, review_threshold + 1), auto_threshold - 1)
        force_review = True
        match_status = MATCH_SAME_BARCODE_DIFFERENT_NAME
        reason_code = MATCH_SAME_BARCODE_DIFFERENT_NAME
        priority = 100
    elif different_barcode and different_size:
        overall = min(overall, 50.0)
        match_status = MATCH_KEEP_SEPARATE
        reason_code = "DIFFERENT_BARCODE_DIFFERENT_SIZE"
    elif different_barcode and name_score >= 0.95:
        overall = min(overall, auto_threshold - 1)
        force_review = True
        reason_code = "SAME_NAME_DIFFERENT_BARCODE"
        priority = 80
    elif missing_barcode and name_score >= 0.9:
        overall = min(overall, auto_threshold - 1)
        force_review = True
        reason_code = "MISSING_BARCODE_HIGH_NAME_SIMILARITY"
        priority = 60

    if overall >= auto_threshold and not force_review:
        recommendation = RECOMMENDATION_SAME
    elif overall >= review_threshold or force_review:
        recommendation = RECOMMENDATION_REVIEW
    else:
        recommendation = RECOMMENDATION_SEPARATE
        match_status = MATCH_KEEP_SEPARATE

    reasons = [
        {"label": "Same brand" if brand_match == 1 else ("Brand missing on one side" if brand_match == 0.5 else "Different brand"), "ok": brand_match == 1},
        {"label": "Same size" if size_match == 1 else ("Size missing on one side" if size_match == 0.5 else "Different size"), "ok": size_match == 1},
        {"label": f"Similar product name: {round(name_score * 100)}%", "ok": name_score >= 0.85},
        {"label": "Same packaging" if packaging_match == 1 else ("Packaging missing on one side" if packaging_match == 0.5 else "Different packaging"), "ok": packaging_match == 1},
        {"label": "Same barcode" if barcode_match == 1 else ("Barcode missing" if missing_barcode else "Different barcode"), "ok": barcode_match == 1},
        {"label": "Same variant" if variant_match == 1 else ("Variant missing on one side" if variant_match == 0.5 else "Different variant"), "ok": variant_match == 1},
    ]
    if a.barcode_status == BARCODE_VALID and b.barcode_status == BARCODE_VALID and same_barcode:
        reasons.append({"label": "Both barcodes GTIN-valid", "ok": True})

    return ScoreResult(
        name_score=round(name_score * 100, 2),
        brand_match=brand_match,
        size_match=size_match,
        variant_match=variant_match,
        packaging_match=packaging_match,
        barcode_match=barcode_match,
        overall_score=round(overall, 2),
        recommendation=recommendation,
        match_status=match_status,
        reason=reason_code,
        reasons=reasons,
        priority=priority,
    )
