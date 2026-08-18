from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, UPLOADS_DIR
from app.db import get_db
from app.matching.rules import JOB_UPLOAD
from app.models.job import Job
from app.schemas.common import UploadResponse
from app.services.excel_service import detect_mapping, preview_frame, read_tabular

router = APIRouter(prefix="/api/files", tags=["files"])


@router.post("/upload", response_model=UploadResponse)
async def upload_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> UploadResponse:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only .xlsx, .xls, and .csv files are supported")

    job_id = str(uuid.uuid4())
    dest_dir = UPLOADS_DIR / job_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"original{suffix}"

    size = 0
    with dest_path.open("wb") as buffer:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                buffer.close()
                shutil.rmtree(dest_dir, ignore_errors=True)
                raise HTTPException(status_code=413, detail="File exceeds 50MB limit")
            buffer.write(chunk)

    try:
        df = read_tabular(dest_path)
    except Exception as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=f"Unable to read file: {exc}") from exc

    columns = [str(c) for c in df.columns]
    mapping = detect_mapping(columns)
    unmapped = [col for col in columns if col not in mapping.values()]

    job = Job(
        id=job_id,
        status=JOB_UPLOAD,
        progress_step="uploaded",
        progress_pct=5,
        original_filename=file.filename or dest_path.name,
        stored_path=str(dest_path),
        row_count=int(len(df)),
        column_count=len(columns),
        source_columns=columns,
        mapping=mapping,
        preview_rows=preview_frame(df),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return UploadResponse(job=job, detected_mapping=mapping, unmapped_columns=unmapped)
