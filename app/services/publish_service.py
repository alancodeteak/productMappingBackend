from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.product import Product
from app.services.admin_api_service import (
    confirm_preview_to_admin,
    send_preview_to_admin,
    send_rows_to_admin,
)
from app.services.publish_mapper import PublishMappingResult, map_clean_products


class PublishService:
    def _load_clean_products(self, db: Session, job_id: str) -> list[Product]:
        return db.query(Product).filter(Product.job_id == job_id).all()

    def _mark_job_published(self, db: Session, job_id: str, succeeded: int) -> None:
        if succeeded <= 0:
            return
        job = db.get(Job, job_id)
        if not job:
            return
        job.status = "PUBLISHED"
        job.progress_step = "Published to shop"
        job.progress_pct = 100
        db.commit()

    def publish_job(
        self,
        db: Session,
        job_id: str,
        *,
        shop_id: str,
        token: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        products = self._load_clean_products(db, job_id)
        mapping: PublishMappingResult = map_clean_products(products)
        skipped_count = len(mapping.skipped)
        errors: list[dict[str, Any]] = [
            {"row": item.excel_row, "barcode": item.barcode, "message": item.message}
            for item in mapping.skipped
        ]

        if not mapping.rows:
            return {
                "shop_id": shop_id,
                "preview_id": None,
                "succeeded": 0,
                "failed": 0,
                "activated": 0,
                "skipped": skipped_count,
                "errors": errors,
            }

        if dry_run:
            return {
                "shop_id": shop_id,
                "preview_id": None,
                "succeeded": len(mapping.rows),
                "failed": 0,
                "activated": 0,
                "skipped": skipped_count,
                "errors": errors,
            }

        result = send_rows_to_admin(mapping.rows, shop_id, token=token)
        errors.extend(result.get("errors", []))
        self._mark_job_published(db, job_id, int(result.get("succeeded") or 0))

        return {
            "shop_id": shop_id,
            "preview_id": None,
            "succeeded": result["succeeded"],
            "failed": result["failed"],
            "activated": result["activated"],
            "skipped": skipped_count,
            "errors": errors,
        }


    def preview_job(
        self,
        db: Session,
        job_id: str,
        *,
        shop_id: str,
        token: str | None = None,
    ) -> dict[str, Any]:
        products = self._load_clean_products(db, job_id)
        mapping: PublishMappingResult = map_clean_products(products)

        if not mapping.rows:
            raise ValueError("No publishable rows found for this job")

        admin_resp = send_preview_to_admin(mapping.rows, shop_id, token=token)

        if "error" in admin_resp:
            raise RuntimeError(admin_resp["error"])

        summary = admin_resp.get("summary") or {}
        results = admin_resp.get("results") or []

        rows_out = []
        for r in results:
            rows_out.append({
                "row_index": r.get("rowIndex", 0),
                "status": r.get("status", "error"),
                "product_id": r.get("productId"),
                "existing": r.get("existing"),
                "proposed": r.get("proposed") or {},
                "price_diff": r.get("priceDiff"),
                "warnings": r.get("warnings") or [],
            })

        return {
            "preview_id": admin_resp.get("previewId", ""),
            "expires_at": admin_resp.get("expiresAt", ""),
            "total": int(summary.get("total", len(results))),
            "to_create": int(summary.get("toCreate", 0)),
            "to_update": int(summary.get("toUpdate", 0)),
            "unchanged": int(summary.get("unchanged", 0)),
            "errors": int(summary.get("errors", 0)),
            "price_increases": int(summary.get("priceIncreases", 0)),
            "price_decreases": int(summary.get("priceDecreases", 0)),
            "rows": rows_out,
        }

    def confirm_job(
        self,
        db: Session,
        job_id: str,
        *,
        shop_id: str,
        preview_id: str,
        token: str | None = None,
    ) -> dict[str, Any]:
        products = self._load_clean_products(db, job_id)
        mapping: PublishMappingResult = map_clean_products(products)
        skipped_count = len(mapping.skipped)
        errors: list[dict[str, Any]] = [
            {"row": item.excel_row, "barcode": item.barcode, "message": item.message}
            for item in mapping.skipped
        ]

        if not mapping.rows:
            return {
                "shop_id": shop_id,
                "preview_id": preview_id,
                "succeeded": 0,
                "failed": 0,
                "activated": 0,
                "skipped": skipped_count,
                "errors": errors,
            }

        result = confirm_preview_to_admin(mapping.rows, shop_id, preview_id=preview_id, token=token)
        errors.extend(result.get("errors", []))
        self._mark_job_published(db, job_id, int(result.get("succeeded") or 0))

        return {
            "shop_id": shop_id,
            "preview_id": preview_id,
            "succeeded": result["succeeded"],
            "failed": result["failed"],
            "activated": result["activated"],
            "skipped": skipped_count,
            "errors": errors,
        }


publish_service = PublishService()
