from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol


class JobRunner(Protocol):
    """Swap FastAPI BackgroundTasks for Celery/RQ later without changing services."""

    def run(self, job_id: str) -> None: ...

from sqlalchemy.orm import Session

from app.matching.rules import (
    BARCODE_INVALID,
    JOB_COMPLETED,
    JOB_FAILED,
    JOB_MATCHING,
    JOB_PROCESSING,
    JOB_REVIEW_READY,
    RECORD_STATUS_INVALID,
)
from app.models.cleaning_log import CleaningLog
from app.models.job import Job
from app.models.product import Product
from app.services.attribute_service import extract_attributes
from app.services.barcode_service import clean_barcode, derive_shop_barcode
from app.services.catalog_fields import CANONICAL_SIZE_UNITS, parse_combined_size_unit
from app.services.cleaning_service import clean_text
from app.services.excel_service import coerce_price, mapped_value, original_row_dict, read_tabular
from app.services.matching_service import run_matching
from app.services.wizard_service import generate_suggestions
from app.services.normalization_service import normalize_brand, normalize_name
from app.services.settings_service import get_settings_payload
from app.utils.values import stringify


def _set_progress(db: Session, job: Job, status: str, step: str, pct: int) -> None:
    job.status = status
    job.progress_step = step
    job.progress_pct = pct
    db.commit()


def process_job(db: Session, job_id: str) -> None:
    job = db.get(Job, job_id)
    if job is None:
        return
    try:
        settings = get_settings_payload(db)
        _set_progress(db, job, JOB_PROCESSING, "Reading Excel", 10)
        df = read_tabular(Path(job.stored_path))
        mapping = job.mapping or {}

        _set_progress(db, job, JOB_PROCESSING, "Cleaning", 25)
        products: list[Product] = []
        logs: list[CleaningLog] = []

        for row_number, (_, row) in enumerate(df.iterrows(), start=1):
            product, row_logs = _build_product(job.id, row_number, row, mapping, settings)
            products.append(product)
            logs.extend(row_logs)

        _set_progress(db, job, JOB_PROCESSING, "Normalizing", 45)
        db.add_all(products)
        db.flush()
        for log in logs:
            db.add(log)
        db.commit()

        products = db.query(Product).filter(Product.job_id == job_id).all()
        _set_progress(db, job, JOB_MATCHING, "Finding matches", 70)
        run_matching(db, products, settings)
        generate_suggestions(db, job_id, products)
        db.commit()

        _set_progress(db, job, JOB_REVIEW_READY, "Generating review queue", 90)
        job.status = JOB_COMPLETED
        job.progress_step = "Completed"
        job.progress_pct = 100
        job.completed_at = datetime.utcnow()
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.get(Job, job_id)
        if job is not None:
            job.status = JOB_FAILED
            job.progress_step = "Failed"
            job.error = str(exc)
            db.commit()
        raise


def _build_product(
    job_id: str,
    source_row_id: int,
    row,
    mapping: dict[str, str | None],
    settings: dict[str, Any],
) -> tuple[Product, list[CleaningLog]]:
    logs: list[CleaningLog] = []
    original = original_row_dict(row)

    raw_name = mapped_value(row, mapping, "name")
    source_name = stringify(raw_name)
    if source_name:
        source_name = source_name.strip() or None
    cleaned_name, name_clean_changes = clean_text(raw_name)
    normalized_name, name_norm_changes = normalize_name(raw_name, settings.get("unit_map") or {})
    name_changes = name_clean_changes + [c for c in name_norm_changes if c not in name_clean_changes]

    raw_barcode = mapped_value(row, mapping, "barcode")
    barcode_result = clean_barcode(raw_barcode)
    clean_code = barcode_result.clean
    original_barcode = barcode_result.original
    barcode_status = barcode_result.status
    barcode_changes = barcode_result.changes
    shop_barcode = derive_shop_barcode(original_barcode, barcode_result.version)

    raw_brand = (
        None
        if mapping.get("brand") == mapping.get("name")
        else mapped_value(row, mapping, "brand")
    )
    cleaned_brand, brand_clean_changes = clean_text(raw_brand)
    normalized_brand, brand_norm_changes = normalize_brand(raw_brand)

    raw_category = mapped_value(row, mapping, "category")
    category, category_changes = clean_text(raw_category)

    raw_unit = (
        None
        if mapping.get("unit") == mapping.get("name")
        else mapped_value(row, mapping, "unit")
    )
    unit_value, unit_changes = clean_text(raw_unit)
    size_value: str | None = None
    if unit_value:
        unit_value = (settings.get("unit_map") or {}).get(unit_value, unit_value)
        combined_size, combined_unit = parse_combined_size_unit(unit_value)
        if combined_size and combined_unit:
            size_value = combined_size
            unit_value = combined_unit
            unit_changes.append(
                f"Split combined unit into size={size_value} unit={unit_value}"
            )
        elif unit_value not in CANONICAL_SIZE_UNITS:
            unit_changes.append(f"Ignored unsupported unit: {unit_value}")
            unit_value = None

    raw_size = (
        None
        if mapping.get("size") in (None, mapping.get("name"))
        else mapped_value(row, mapping, "size")
    )
    if raw_size is not None and size_value is None:
        cleaned_size, _size_changes = clean_text(raw_size)
        if cleaned_size:
            combined_size, combined_unit = parse_combined_size_unit(cleaned_size)
            if combined_size and combined_unit:
                size_value = combined_size
                if not unit_value:
                    unit_value = combined_unit
            else:
                size_value = cleaned_size

    price = coerce_price(mapped_value(row, mapping, "price"))

    attrs = extract_attributes(
        normalized_name,
        explicit_brand=normalized_brand,
        explicit_unit=unit_value,
        packaging_terms=settings.get("packaging_terms") or [],
        flavor_terms=settings.get("flavor_terms") or [],
        brand_is_first_token=bool(settings.get("brand_is_first_token", True)),
    )

    record_status = "ACTIVE"
    cleaning_status = "CLEANED"
    if barcode_status == BARCODE_INVALID:
        cleaning_status = "INVALID_BARCODE"
    if cleaned_name is None:
        cleaning_status = "MISSING_NAME"
        record_status = RECORD_STATUS_INVALID

    product = Product(
        id=str(uuid.uuid4()),
        job_id=job_id,
        source_row_id=source_row_id,
        name=cleaned_name,
        source_name=source_name,
        normalized_name=normalized_name,
        barcode=clean_code,
        shop_barcode=shop_barcode,
        original_barcode=original_barcode,
        barcode_status=barcode_status,
        barcode_version=barcode_result.version,
        barcode_has_mixed=barcode_result.has_mixed,
        brand=cleaned_brand or attrs.brand,
        normalized_brand=attrs.brand,
        category=category,
        variant=attrs.variant,
        flavor=attrs.flavor,
        size=size_value or attrs.size,
        unit=unit_value or attrs.unit,
        packaging=attrs.packaging,
        price=price,
        original_data=original,
        cleaning_status=cleaning_status,
        record_status=record_status,
    )

    def add_log(field: str, original_value: Any, cleaned: str | None, changes: list[str]) -> None:
        if not changes:
            return
        logs.append(
            CleaningLog(
                job_id=job_id,
                product_id=product.id,
                field=field,
                original=stringify(original_value),
                cleaned=cleaned,
                changes=changes,
            )
        )

    add_log("name", raw_name, normalized_name, name_changes)
    add_log("barcode", raw_barcode, clean_code, barcode_changes)
    add_log("brand", raw_brand, attrs.brand, brand_clean_changes + brand_norm_changes)
    add_log("category", raw_category, category, category_changes)
    add_log("unit", raw_unit, product.unit, unit_changes)
    return product, logs
