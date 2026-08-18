from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.catalog_db import get_catalog_db
from app.config import CATALOG_SHOPS, PUBLISH_ROLES
from app.db import get_db
from app.models.job import Job
from app.schemas.common import PublishErrorOut, PublishRequest, PublishResponse
from app.services.publish_service import publish_service

router = APIRouter(prefix="/api/jobs", tags=["publish"])


def _resolve_shop_id(shop_id: str) -> str:
    allowed = {shop["id"] for shop in CATALOG_SHOPS}
    if shop_id not in allowed:
        raise HTTPException(status_code=400, detail="Unknown shop_id")
    return shop_id


@router.post("/{job_id}/publish", response_model=PublishResponse)
def publish_job(
    job_id: str,
    body: PublishRequest,
    db: Session = Depends(get_db),
    catalog: Session = Depends(get_catalog_db),
) -> PublishResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    shop_id = _resolve_shop_id(body.shop_id)
    shop = catalog.execute(
        text(
            """
            SELECT id::text, status
            FROM public.shops
            WHERE id = CAST(:shop_id AS uuid)
            LIMIT 1
            """
        ),
        {"shop_id": shop_id},
    ).mappings().first()
    if shop is None:
        raise HTTPException(status_code=404, detail="Shop not found in catalog database")
    if shop["status"] != "active":
        raise HTTPException(status_code=400, detail="Shop is not active")

    result = publish_service.publish_job(
        db,
        catalog,
        job_id,
        role=next(iter(PUBLISH_ROLES)),
        shop_id=shop_id,
        dry_run=body.dry_run,
    )
    return PublishResponse(
        shop_id=result["shop_id"],
        preview_id=result.get("preview_id"),
        succeeded=result["succeeded"],
        failed=result["failed"],
        activated=result["activated"],
        skipped=result["skipped"],
        errors=[PublishErrorOut(**item) for item in result.get("errors", [])],
    )
