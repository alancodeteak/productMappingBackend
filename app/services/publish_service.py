from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.config import PUBLISH_ROLES
from app.models.product import Product
from app.services.catalog_publish_db import upsert_shop_product
from app.services.publish_mapper import PublishMappingResult, map_clean_products


class PublishService:
    def _load_clean_products(self, db: Session, job_id: str) -> list[Product]:
        return db.query(Product).filter(Product.job_id == job_id).all()

    def publish_job(
        self,
        db: Session,
        catalog: Session,
        job_id: str,
        *,
        role: str,
        shop_id: str,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        if role not in PUBLISH_ROLES:
            return {
                "shop_id": shop_id,
                "preview_id": None,
                "succeeded": 0,
                "failed": 0,
                "activated": 0,
                "skipped": 0,
                "errors": [{"row": 0, "barcode": None, "message": "Role not allowed to publish"}],
            }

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

        succeeded = 0
        failed = 0
        activated = 0

        for item in mapping.rows:
            try:
                result = upsert_shop_product(catalog, shop_id=shop_id, mapped=item)
                catalog.commit()
                succeeded += 1
                if result.get("action") in {"inserted", "updated"}:
                    activated += 1
            except Exception as exc:
                catalog.rollback()
                failed += 1
                errors.append(
                    {
                        "row": item.excel_row,
                        "barcode": item.row.get("barcode"),
                        "message": str(exc),
                    }
                )

        return {
            "shop_id": shop_id,
            "preview_id": None,
            "succeeded": succeeded,
            "failed": failed,
            "activated": activated,
            "skipped": skipped_count,
            "errors": errors,
        }


publish_service = PublishService()
