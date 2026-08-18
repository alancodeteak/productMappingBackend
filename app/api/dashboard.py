from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.common import StatisticsOut
from app.services.statistics_service import compute_statistics

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/statistics", response_model=StatisticsOut)
def statistics(job_id: str | None = Query(default=None), db: Session = Depends(get_db)) -> StatisticsOut:
    return compute_statistics(db, job_id)
