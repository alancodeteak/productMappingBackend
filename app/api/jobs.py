from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import EXPORTS_DIR, PROCESSED_DIR
from app.db import SessionLocal, get_db
from app.matching.rules import CANONICAL_FIELDS, JOB_QUEUED
from app.models.cleaning_log import CleaningLog
from app.models.job import Job
from app.schemas.common import CleaningLogOut, JobOut, MappingUpdate, StatisticsOut
from app.services.pipeline import process_job
from app.services.statistics_service import compute_statistics

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _run_job(job_id: str) -> None:
    db = SessionLocal()
    try:
        process_job(db, job_id)
    finally:
        db.close()


@router.get("", response_model=list[JobOut])
def list_jobs(db: Session = Depends(get_db)) -> list[Job]:
    return db.query(Job).order_by(Job.uploaded_at.desc()).all()


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, db: Session = Depends(get_db)) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.delete("/{job_id}")
def delete_job(job_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status in {"QUEUED", "PROCESSING", "MATCHING"}:
        raise HTTPException(status_code=409, detail="Wait for processing to finish before deleting this sheet")

    upload_dir = Path(job.stored_path).parent
    db.delete(job)
    db.commit()

    shutil.rmtree(upload_dir, ignore_errors=True)
    shutil.rmtree(PROCESSED_DIR / job_id, ignore_errors=True)
    for export_path in EXPORTS_DIR.glob(f"{job_id}_*"):
        if export_path.is_file():
            export_path.unlink(missing_ok=True)
        elif export_path.is_dir():
            shutil.rmtree(export_path, ignore_errors=True)
    return {"deleted": True}


@router.put("/{job_id}/mapping", response_model=JobOut)
def update_mapping(job_id: str, payload: MappingUpdate, db: Session = Depends(get_db)) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    cleaned: dict[str, str | None] = {field: None for field in CANONICAL_FIELDS}
    for field, column in payload.mapping.items():
        if field in cleaned:
            cleaned[field] = column
    job.mapping = cleaned
    db.commit()
    db.refresh(job)
    return job


@router.post("/{job_id}/process", response_model=JobOut)
def start_process(
    job_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if not (job.mapping or {}).get("name"):
        raise HTTPException(status_code=400, detail="Map a Product Name column before processing")
    job.status = JOB_QUEUED
    job.progress_step = "queued"
    job.progress_pct = 8
    job.error = None
    db.commit()
    db.refresh(job)
    background_tasks.add_task(_run_job, job_id)
    return job


@router.get("/{job_id}/statistics", response_model=StatisticsOut)
def job_statistics(job_id: str, db: Session = Depends(get_db)) -> StatisticsOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return compute_statistics(db, job_id)


@router.get("/{job_id}/logs", response_model=list[CleaningLogOut])
def job_logs(job_id: str, db: Session = Depends(get_db)) -> list[CleaningLog]:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return (
        db.query(CleaningLog)
        .filter(CleaningLog.job_id == job_id)
        .order_by(CleaningLog.created_at.asc())
        .limit(2000)
        .all()
    )
