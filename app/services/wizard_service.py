from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session

from app.models.product import Product
from app.services.catalog_fields import CANONICAL_SIZE_UNITS
from app.services.clean_query import is_plain_ok_product
from app.models.review import ReviewItem
from app.models.suggestion import (
    KIND_BARCODE_DIFF,
    KIND_BARCODE_VERSION,
    KIND_BRAND,
    KIND_LEADING_SYMBOL,
    KIND_ORIGINAL_PICK,
    KIND_UNIDENTIFIED,
    KIND_UNIT,
    STEP_KINDS,
    SUGGESTION_PENDING,
    Suggestion,
)

WIZARD_STEPS = [
    "exact",
    "barcode_13",
    "barcode_12",
    "barcode_version",
    "barcode_other",
    "barcode_mixed",
    "barcode_diff",
    "leading_symbols",
    "names_upper",
    "names_lower",
    "units",
    "brands",
    "reviews",
    "unidentified",
    "apply",
]


def _is_numeric_original(product: Product) -> bool:
    original = product.original_barcode or product.barcode or ""
    return original.isdigit()


def barcode_bucket(product: Product) -> str:
    if product.barcode_has_mixed:
        return "barcode_mixed"
    if product.barcode_version is not None and product.barcode and len(product.barcode) in {12, 13}:
        return "barcode_version"
    if product.barcode and len(product.barcode) == 13 and _is_numeric_original(product) and product.barcode_version is None:
        return "barcode_13"
    if product.barcode and len(product.barcode) == 12 and _is_numeric_original(product) and product.barcode_version is None:
        return "barcode_12"
    return "barcode_other"


def _source_name(product: Product) -> str:
    return product.source_name or product.name or product.normalized_name or ""


def name_case_bucket(product: Product) -> str:
    source = _source_name(product)
    if source and any(ch.islower() for ch in source):
        return "names_lower"
    return "names_upper"


def same_product_key(product: Product) -> tuple:
    return (
        product.normalized_name or "",
        product.normalized_brand or "",
        product.size or "",
        product.unit or "",
    )


def generate_suggestions(db: Session, job_id: str, products: list[Product]) -> None:
    existing = db.query(Suggestion).filter(Suggestion.job_id == job_id).count()
    if existing:
        return

    groups: dict[str, list[Product]] = defaultdict(list)
    for product in products:
        if product.duplicate_group_id:
            groups[product.duplicate_group_id].append(product)
    for group_id, members in groups.items():
        if len(members) < 2:
            continue
        db.add(
            Suggestion(
                job_id=job_id,
                kind=KIND_ORIGINAL_PICK,
                status=SUGGESTION_PENDING,
                payload={
                    "duplicate_group_id": group_id,
                    "member_ids": [p.id for p in members],
                    "reason": members[0].duplicate_reason,
                },
            )
        )

    by_core: dict[str, list[Product]] = defaultdict(list)
    for product in products:
        if product.barcode and len(product.barcode) in {12, 13}:
            by_core[product.barcode].append(product)
    for core, members in by_core.items():
        versions = {p.barcode_version for p in members if p.barcode_version is not None}
        if not versions:
            continue
        newest = max(versions)
        oldest = min(v for v in versions)
        db.add(
            Suggestion(
                job_id=job_id,
                kind=KIND_BARCODE_VERSION,
                status=SUGGESTION_PENDING,
                payload={
                    "barcode": core,
                    "updated_version": newest,
                    "old_version": oldest,
                    "member_ids": [p.id for p in members],
                    "updated_product_ids": [p.id for p in members if p.barcode_version == newest],
                    "old_product_ids": [p.id for p in members if p.barcode_version != newest],
                },
            )
        )

    keyed: dict[tuple, list[Product]] = defaultdict(list)
    for product in products:
        key = same_product_key(product)
        if key[0]:
            keyed[key].append(product)
    for key, members in keyed.items():
        barcodes = {p.barcode for p in members if p.barcode}
        if len(members) < 2 or len(barcodes) < 2:
            continue
        db.add(
            Suggestion(
                job_id=job_id,
                kind=KIND_BARCODE_DIFF,
                status=SUGGESTION_PENDING,
                payload={
                    "normalized_name": key[0],
                    "brand": key[1],
                    "size": key[2],
                    "unit": key[3],
                    "member_ids": [p.id for p in members],
                },
            )
        )

    db.flush()
    ensure_leading_symbol_suggestions(db, job_id, products)
    ensure_attribute_suggestions(db, job_id, products)
    ensure_unidentified_suggestions(db, job_id, products)


def claimed_product_ids(products: list[Product], suggestions: list[Suggestion], reviews: list[ReviewItem]) -> set[str]:
    claimed: set[str] = set()
    for item in suggestions:
        if item.kind in {KIND_ORIGINAL_PICK, KIND_BARCODE_VERSION, KIND_BARCODE_DIFF}:
            claimed.update((item.payload or {}).get("member_ids") or [])
            if item.target_product_id:
                claimed.add(item.target_product_id)
    for product in products:
        if product.record_status in {"DUPLICATE", "MERGED"}:
            claimed.add(product.id)
        if product.match_status == "EXACT_DUPLICATE":
            claimed.add(product.id)
    for item in reviews:
        if item.status in {"PENDING", "SAME_AWAITING_ORIGINAL", "APPROVED_SAME"}:
            claimed.add(item.product_a_id)
            claimed.add(item.product_b_id)
    return claimed


def unidentified_products(products: list[Product], suggestions: list[Suggestion], reviews: list[ReviewItem]) -> list[Product]:
    claimed = claimed_product_ids(products, suggestions, reviews)
    return [
        product
        for product in products
        if product.id not in claimed
        and product.record_status not in {"DUPLICATE", "MERGED"}
        and not is_plain_ok_product(product)
    ]


def unidentified_reasons(product: Product) -> list[str]:
    """Plain-English reasons this row did not hit a copy / barcode / maybe-same rule."""
    reasons: list[str] = []
    raw_name = product.source_name or product.name or ""
    name = raw_name.strip()
    raw_barcode = product.original_barcode or product.barcode or ""
    barcode = raw_barcode.strip()

    if not raw_name:
        reasons.append("No product name")
    elif not name:
        reasons.append("Name is only empty spaces")
    else:
        if raw_name != name:
            reasons.append("Name has leading or trailing empty spaces")
        if "  " in raw_name:
            reasons.append("Name has extra empty spaces")

    if not raw_barcode:
        reasons.append("No barcode")
    elif not barcode:
        reasons.append("Barcode is only empty spaces")
    else:
        if raw_barcode != barcode:
            reasons.append("Barcode has leading or trailing empty spaces")
        if product.barcode_status == "MISSING":
            reasons.append("No barcode")
        elif product.barcode_status == "INVALID":
            reasons.append("Barcode looks invalid")
        elif product.barcode_status == "SUSPICIOUS":
            reasons.append("Barcode is unusually short or long")
        if product.barcode_has_mixed:
            reasons.append("Barcode has letters, not only numbers")
        if product.barcode and len(product.barcode) not in {12, 13}:
            reasons.append("Barcode is not a normal 12 or 13 digit code")

    if product.price is None:
        reasons.append("No price")
    if not (product.size or product.unit):
        reasons.append("No size or unit")

    if product.match_status == "KEEP_SEPARATE":
        reasons.append("Looked a bit like another row, but not similar enough to ask")
    elif not product.match_status:
        reasons.append("No other row matched as a copy")

    if not reasons:
        reasons.append("Unique row — no copy, barcode pair, or maybe-same match")
    return reasons


def trim_leading_symbols(value: str | None) -> str | None:
    """Remove characters before the first Unicode letter or number."""
    if not value:
        return None
    first_alnum = next((index for index, char in enumerate(value) if char.isalnum()), None)
    if first_alnum is None:
        return None
    return value[first_alnum:].strip() or None


def ensure_leading_symbol_suggestions(db: Session, job_id: str, products: list[Product] | None = None) -> None:
    if products is None:
        products = db.query(Product).filter(Product.job_id == job_id).all()
    existing = {
        item.target_product_id
        for item in db.query(Suggestion).filter(
            Suggestion.job_id == job_id,
            Suggestion.kind == KIND_LEADING_SYMBOL,
        )
        if item.target_product_id
    }
    added = False
    for product in products:
        current = product.name or product.normalized_name
        cleaned = trim_leading_symbols(current)
        if not current or not cleaned or cleaned == current or product.id in existing:
            continue
        db.add(
            Suggestion(
                job_id=job_id,
                kind=KIND_LEADING_SYMBOL,
                status=SUGGESTION_PENDING,
                target_product_id=product.id,
                payload={
                    "original_name": current,
                    "original_normalized_name": product.normalized_name,
                    "cleaned_name": cleaned,
                    "label": f"{current} → {cleaned}",
                },
            )
        )
        added = True
    if added:
        db.commit()


def ensure_attribute_suggestions(db: Session, job_id: str, products: list[Product] | None = None) -> None:
    if products is None:
        products = db.query(Product).filter(Product.job_id == job_id).all()
    suggestions = db.query(Suggestion).filter(Suggestion.job_id == job_id).all()
    added = False
    unit_suggestions = [item for item in suggestions if item.kind == KIND_UNIT]
    legacy_units = [item for item in unit_suggestions if not (item.payload or {}).get("member_ids")]
    legacy_statuses: dict[tuple[str, str], list[str]] = defaultdict(list)
    if legacy_units:
        by_product_id = {product.id: product for product in products}
        for item in legacy_units:
            product = by_product_id.get(item.target_product_id or "")
            key = valid_size_key(product) if product else None
            if key:
                legacy_statuses[key].append(item.status)
            db.delete(item)
        unit_suggestions = [item for item in unit_suggestions if item not in legacy_units]
        added = True

    covered_ids = {
        product_id
        for item in unit_suggestions
        for product_id in ((item.payload or {}).get("member_ids") or ([item.target_product_id] if item.target_product_id else []))
    }
    existing_size_keys = {
        ((item.payload or {}).get("size"), (item.payload or {}).get("unit"))
        for item in unit_suggestions
        if (item.payload or {}).get("member_ids")
    }
    size_groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for product in products:
        key = valid_size_key(product)
        if key and product.id not in covered_ids:
            size_groups[key].append(product.id)
    for (size, unit), ids in size_groups.items():
        unique_ids = list(dict.fromkeys(ids))
        if len(unique_ids) < 2 or (size, unit) in existing_size_keys:
            continue
        previous_statuses = legacy_statuses.get((size, unit), [])
        if SUGGESTION_PENDING in previous_statuses or not previous_statuses:
            status = SUGGESTION_PENDING
        elif "ACCEPTED" in previous_statuses:
            status = "ACCEPTED"
        elif "APPLIED" in previous_statuses:
            status = "APPLIED"
        else:
            status = "REJECTED"
        db.add(
            Suggestion(
                job_id=job_id,
                kind=KIND_UNIT,
                status=status,
                payload={
                    "size": size,
                    "unit": unit,
                    "label": f"{size}{unit}",
                    "member_ids": unique_ids,
                },
            )
        )
        added = True
    if not any(item.kind == KIND_BRAND for item in suggestions):
        first_words: dict[str, list[str]] = defaultdict(list)
        for product in products:
            source = _source_name(product).strip()
            if not source:
                continue
            first = source.split()[0].upper()
            if first.isalpha() and len(first) > 1:
                first_words[first].append(product.id)
        for brand, ids in first_words.items():
            unique_ids = list(dict.fromkeys(ids))
            if len(unique_ids) > 2:
                db.add(
                    Suggestion(
                        job_id=job_id,
                        kind=KIND_BRAND,
                        status=SUGGESTION_PENDING,
                        payload={"brand": brand, "member_ids": unique_ids},
                    )
                )
                added = True
    if added:
        db.commit()


def valid_size_key(product: Product) -> tuple[str, str] | None:
    """Return only a measurement visibly present in the product name."""
    size = (product.size or "").strip()
    unit = (product.unit or "").strip().upper()
    if not size or unit not in CANONICAL_SIZE_UNITS:
        return None
    name = product.normalized_name or product.name or product.source_name or ""
    pattern = rf"(?<![\d.]){re.escape(size)}\s*{re.escape(unit)}(?:S)?\b"
    if not re.search(pattern, name.upper()):
        return None
    return size, unit


def ensure_unidentified_suggestions(db: Session, job_id: str, products: list[Product] | None = None) -> None:
    if products is None:
        products = db.query(Product).filter(Product.job_id == job_id).all()
    suggestions = db.query(Suggestion).filter(Suggestion.job_id == job_id).all()
    reviews = db.query(ReviewItem).filter(ReviewItem.job_id == job_id).all()
    existing = {s.target_product_id for s in suggestions if s.kind == KIND_UNIDENTIFIED and s.target_product_id}
    added = False
    for product in unidentified_products(products, suggestions, reviews):
        if product.id in existing:
            continue
        db.add(
            Suggestion(
                job_id=job_id,
                kind=KIND_UNIDENTIFIED,
                status=SUGGESTION_PENDING,
                target_product_id=product.id,
                payload={"reason": "NO_RULE", "reasons": unidentified_reasons(product)},
            )
        )
        added = True
    if added:
        db.commit()


def excel_row(product: Product) -> int:
    """Excel row including the header (first product is row 2)."""
    return product.source_row_id + 1


def _product_out_extra(product: Product) -> dict[str, Any]:
    return {
        "id": product.id,
        "source_row_id": product.source_row_id,
        "excel_row": excel_row(product),
        "name": product.name,
        "source_name": product.source_name,
        "normalized_name": product.normalized_name,
        "barcode": product.barcode,
        "shop_barcode": product.shop_barcode,
        "original_barcode": product.original_barcode,
        "barcode_status": product.barcode_status,
        "barcode_version": product.barcode_version,
        "barcode_has_mixed": product.barcode_has_mixed,
        "brand": product.brand,
        "normalized_brand": product.normalized_brand,
        "size": product.size,
        "unit": product.unit,
        "packaging": product.packaging,
        "price": product.price,
        "record_status": product.record_status,
        "match_status": product.match_status,
        "duplicate_group_id": product.duplicate_group_id,
    }


def wizard_step_payload(db: Session, job_id: str, step: str, pending_only: bool = True) -> dict[str, Any]:
    if step not in WIZARD_STEPS:
        raise KeyError(step)
    products = db.query(Product).filter(Product.job_id == job_id).all()
    if step == "leading_symbols":
        ensure_leading_symbol_suggestions(db, job_id, products)
    if step in {"units", "brands"}:
        ensure_attribute_suggestions(db, job_id, products)
    if step == "unidentified":
        ensure_unidentified_suggestions(db, job_id, products)
    all_suggestions = db.query(Suggestion).filter(Suggestion.job_id == job_id).all()
    suggestions = all_suggestions
    if pending_only:
        suggestions = [s for s in suggestions if s.status == SUGGESTION_PENDING]
    by_id = {p.id: p for p in products}

    index = WIZARD_STEPS.index(step)
    result: dict[str, Any] = {
        "step": step,
        "index": index,
        "total_steps": len(WIZARD_STEPS),
        "steps": WIZARD_STEPS,
        "products": [],
        "groups": [],
        "suggestions": [],
        "decided": [],
    }

    def suggestion_out(item: Suggestion) -> dict[str, Any]:
        return {
            "id": item.id,
            "kind": item.kind,
            "status": item.status,
            "target_product_id": item.target_product_id,
            "payload": item.payload or {},
        }

    kinds = STEP_KINDS.get(step)
    if kinds:
        result["decided"] = [
            suggestion_out(s)
            for s in all_suggestions
            if s.kind in kinds and s.status != SUGGESTION_PENDING and not (s.kind == KIND_ORIGINAL_PICK and (s.payload or {}).get("review_id"))
        ]
    elif step == "reviews":
        decided_reviews = (
            db.query(ReviewItem)
            .filter(ReviewItem.job_id == job_id, ReviewItem.status != "PENDING")
            .order_by(ReviewItem.reviewed_at.desc())
            .limit(50)
            .all()
        )
        result["decided"] = [
            {
                "id": item.id,
                "kind": "REVIEW",
                "status": item.status,
                "target_product_id": None,
                "payload": {
                    "product_a_id": item.product_a_id,
                    "product_b_id": item.product_b_id,
                    "label": f"{(by_id.get(item.product_a_id).normalized_name if by_id.get(item.product_a_id) else 'A')} vs {(by_id.get(item.product_b_id).normalized_name if by_id.get(item.product_b_id) else 'B')}",
                },
            }
            for item in decided_reviews
            if item.status != "SAME_AWAITING_ORIGINAL"
        ]

    if step == "exact":
        grouped: dict[str, list[Product]] = defaultdict(list)
        for product in products:
            if product.duplicate_group_id and product.match_status == "EXACT_DUPLICATE":
                grouped[product.duplicate_group_id].append(product)
        picks = [s for s in suggestions if s.kind == KIND_ORIGINAL_PICK]
        groups = []
        for gid, members in grouped.items():
            if len(members) < 2:
                continue
            suggestion = next((s for s in picks if (s.payload or {}).get("duplicate_group_id") == gid), None)
            if pending_only and suggestion is None:
                continue
            groups.append(
                {
                    "duplicate_group_id": gid,
                    "reason": members[0].duplicate_reason,
                    "products": [_product_out_extra(p) for p in members],
                    "suggestion": suggestion_out(suggestion) if suggestion else None,
                }
            )
        result["groups"] = groups
        result["suggestions"] = [suggestion_out(s) for s in picks]
        return result

    if step in {"barcode_13", "barcode_12", "barcode_other", "barcode_mixed"}:
        result["products"] = [_product_out_extra(p) for p in products if barcode_bucket(p) == step]
        return result

    if step == "barcode_version":
        version_sugs = [s for s in suggestions if s.kind == KIND_BARCODE_VERSION]
        groups = []
        for item in version_sugs:
            payload = item.payload or {}
            members = [by_id[pid] for pid in payload.get("member_ids", []) if pid in by_id]
            updated = [p for p in members if p.barcode_version == payload.get("updated_version")]
            old = [p for p in members if p.barcode_version != payload.get("updated_version")]
            groups.append(
                {
                    "barcode": payload.get("barcode"),
                    "updated_version": payload.get("updated_version"),
                    "old_version": payload.get("old_version"),
                    "updated": [_product_out_extra(p) for p in updated],
                    "old": [_product_out_extra(p) for p in old],
                    "suggestion": suggestion_out(item),
                }
            )
        if not groups:
            grouped_core: dict[str, list[Product]] = defaultdict(list)
            for product in products:
                if barcode_bucket(product) == "barcode_version":
                    grouped_core[product.barcode or ""].append(product)
            for core, members in grouped_core.items():
                versions = [p.barcode_version for p in members if p.barcode_version is not None]
                newest = max(versions) if versions else None
                groups.append(
                    {
                        "barcode": core,
                        "updated_version": newest,
                        "old_version": min(versions) if versions else None,
                        "updated": [_product_out_extra(p) for p in members if p.barcode_version == newest],
                        "old": [_product_out_extra(p) for p in members if p.barcode_version != newest],
                        "suggestion": None,
                    }
                )
        result["groups"] = groups
        result["suggestions"] = [suggestion_out(s) for s in version_sugs]
        return result

    if step == "barcode_diff":
        diff_sugs = [s for s in suggestions if s.kind == KIND_BARCODE_DIFF]
        groups = []
        for item in diff_sugs:
            payload = item.payload or {}
            members = [by_id[pid] for pid in payload.get("member_ids", []) if pid in by_id]
            if len(members) < 2:
                continue
            groups.append(
                {
                    "normalized_name": payload.get("normalized_name"),
                    "brand": payload.get("brand"),
                    "size": payload.get("size"),
                    "unit": payload.get("unit"),
                    "products": [_product_out_extra(p) for p in members],
                    "suggestion": suggestion_out(item),
                }
            )
        if not groups:
            keyed: dict[tuple, list[Product]] = defaultdict(list)
            for product in products:
                key = same_product_key(product)
                if key[0]:
                    keyed[key].append(product)
            for key, members in keyed.items():
                barcodes = {p.barcode for p in members}
                if len(members) > 1 and len(barcodes) > 1:
                    groups.append(
                        {
                            "normalized_name": key[0],
                            "brand": key[1],
                            "size": key[2],
                            "unit": key[3],
                            "products": [_product_out_extra(p) for p in members],
                            "suggestion": None,
                        }
                    )
        result["groups"] = groups
        result["suggestions"] = [suggestion_out(s) for s in diff_sugs]
        return result

    if step == "leading_symbols":
        name_suggestions = [s for s in suggestions if s.kind == KIND_LEADING_SYMBOL]
        result["suggestions"] = [suggestion_out(s) for s in name_suggestions]
        result["products"] = [
            _product_out_extra(by_id[s.target_product_id])
            for s in name_suggestions
            if s.target_product_id and s.target_product_id in by_id
        ]
        return result

    if step in {"names_upper", "names_lower"}:
        result["products"] = [_product_out_extra(p) for p in products if name_case_bucket(p) == step]
        return result

    if step == "units":
        unit_sugs = [s for s in suggestions if s.kind == KIND_UNIT]
        result["suggestions"] = [suggestion_out(s) for s in unit_sugs]
        result["groups"] = [
            {
                "size": (s.payload or {}).get("size"),
                "unit": (s.payload or {}).get("unit"),
                "label": (s.payload or {}).get("label"),
                "products": [
                    _product_out_extra(by_id[pid])
                    for pid in (s.payload or {}).get("member_ids", [])
                    if pid in by_id
                ],
                "suggestion": suggestion_out(s),
            }
            for s in unit_sugs
        ]
        return result

    if step == "brands":
        brand_sugs = [s for s in suggestions if s.kind == KIND_BRAND]
        result["suggestions"] = [suggestion_out(s) for s in brand_sugs]
        result["groups"] = [
            {
                "brand": (s.payload or {}).get("brand"),
                "products": [_product_out_extra(by_id[pid]) for pid in (s.payload or {}).get("member_ids", []) if pid in by_id],
                "suggestion": suggestion_out(s),
            }
            for s in brand_sugs
        ]
        return result

    if step == "reviews":
        pending = db.query(ReviewItem).filter(ReviewItem.job_id == job_id, ReviewItem.status == "PENDING").count()
        awaiting = db.query(ReviewItem).filter(ReviewItem.job_id == job_id, ReviewItem.status == "SAME_AWAITING_ORIGINAL").count()
        result["pending_reviews"] = pending
        result["awaiting_original"] = awaiting
        return result

    if step == "unidentified":
        all_suggestions = db.query(Suggestion).filter(Suggestion.job_id == job_id).all()
        reviews = db.query(ReviewItem).filter(ReviewItem.job_id == job_id).all()
        current_ids = {p.id for p in unidentified_products(products, all_suggestions, reviews)}
        rows = [s for s in suggestions if s.kind == KIND_UNIDENTIFIED and s.target_product_id in current_ids]
        result["suggestions"] = [suggestion_out(s) for s in rows]
        result["products"] = []
        for item in rows:
            product = by_id.get(item.target_product_id or "")
            if not product:
                continue
            row = _product_out_extra(product)
            row["reasons"] = unidentified_reasons(product)
            result["products"].append(row)
        return result

    accepted = [s for s in suggestions if s.status == "ACCEPTED"]
    result["suggestions"] = [suggestion_out(s) for s in accepted]
    result["accepted_count"] = len(accepted)
    result["pending_count"] = sum(1 for s in suggestions if s.status == SUGGESTION_PENDING)
    result["rejected_count"] = sum(1 for s in suggestions if s.status == "REJECTED")
    return result
