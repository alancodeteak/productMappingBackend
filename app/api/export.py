from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.job import Job
from app.services.export_service import write_clean_list, write_sheet, write_workbook

router = APIRouter(prefix="/api/export", tags=["export"])

SHEETS = {
    "cleaned": None,
    "review": "review_queue",
    "clean_products": "clean_products",
    "exact_duplicates": "exact_duplicates",
    "review_queue": "review_queue",
    "invalid_data": "invalid_data",
    "kept_separate": "kept_separate",
    "normalization_log": "normalization_log",
    "statistics": "statistics",
}


@router.get("/clean-list")
def export_clean_list(job_id: str, db: Session = Depends(get_db)) -> FileResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    path = write_clean_list(db, job_id)
    return FileResponse(
        path,
        filename="clean_list.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/cleaned")
def export_cleaned(job_id: str, db: Session = Depends(get_db)) -> FileResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    path = write_workbook(db, job_id)
    return FileResponse(
        path,
        filename="cleaned_products.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/review")
def export_review(job_id: str, db: Session = Depends(get_db)) -> FileResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    path = write_sheet(db, job_id, "review_queue")
    return FileResponse(
        path,
        filename="review_queue.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/{sheet}")
def export_sheet(sheet: str, job_id: str, db: Session = Depends(get_db)) -> FileResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if sheet not in SHEETS or SHEETS[sheet] is None:
        if sheet == "cleaned":
            return export_cleaned(job_id, db)
        raise HTTPException(status_code=404, detail="Unknown export sheet")
    path = write_sheet(db, job_id, SHEETS[sheet])
    return FileResponse(
        path,
        filename=f"{sheet}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
