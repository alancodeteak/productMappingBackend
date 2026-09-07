from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import CATALOG_SHOPS
from app.db import get_db
from app.models.job import Job
from app.schemas.common import (
    ConfirmRequest,
    PreviewRequest,
    PreviewResponse,
    PreviewRowOut,
    PublishErrorOut,
    PublishRequest,
    PublishResponse,
)
from app.services.publish_service import publish_service

router = APIRouter(prefix="/api/jobs", tags=["publish"])


def _resolve_shop_id(shop_id: str) -> str:
    value = (shop_id or "").strip()
    if not value:
        raise HTTPException(status_code=400, detail="shop_id is required")
    # Prefer configured shops when present; otherwise allow the shop from staff login.
    allowed = {shop["id"] for shop in CATALOG_SHOPS}
    if allowed and value not in allowed:
        # Still accept UUID-shaped shop ids from live admin /auth/shops.
        if len(value) < 8:
            raise HTTPException(status_code=400, detail="Unknown shop_id")
    return value


@router.post("/{job_id}/publish", response_model=PublishResponse)
def publish_job(
    job_id: str,
    body: PublishRequest,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> PublishResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    shop_id = _resolve_shop_id(body.shop_id)

    token: str | None = None
    if authorization:
        value = authorization.strip()
        if value.lower().startswith("bearer "):
            token = value[7:].strip() or None

    result = publish_service.publish_job(
        db,
        job_id,
        shop_id=shop_id,
        token=token,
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


@router.post("/{job_id}/preview", response_model=PreviewResponse)
def preview_job(
    job_id: str,
    body: PreviewRequest,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> PreviewResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    shop_id = _resolve_shop_id(body.shop_id)

    token: str | None = None
    if authorization:
        value = authorization.strip()
        if value.lower().startswith("bearer "):
            token = value[7:].strip() or None

    try:
        result = publish_service.preview_job(db, job_id, shop_id=shop_id, token=token)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return PreviewResponse(
        preview_id=result["preview_id"],
        expires_at=result["expires_at"],
        total=result["total"],
        to_create=result["to_create"],
        to_update=result["to_update"],
        unchanged=result["unchanged"],
        errors=result["errors"],
        price_increases=result["price_increases"],
        price_decreases=result["price_decreases"],
        rows=[PreviewRowOut(**row) for row in result["rows"]],
    )


@router.post("/{job_id}/confirm", response_model=PublishResponse)
def confirm_job(
    job_id: str,
    body: ConfirmRequest,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> PublishResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    shop_id = _resolve_shop_id(body.shop_id)

    token: str | None = None
    if authorization:
        value = authorization.strip()
        if value.lower().startswith("bearer "):
            token = value[7:].strip() or None

    result = publish_service.confirm_job(
        db, job_id, shop_id=shop_id, preview_id=body.preview_id, token=token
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
