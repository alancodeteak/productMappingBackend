from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.job import Job
from app.models.suggestion import Suggestion
from app.schemas.common import BulkIds, BulkSuggestionUpdate, SuggestionOut, SuggestionUpdate
from app.services.suggestion_service import apply_accepted, suggestion_summary, undo_suggestions, update_suggestion
from app.services.wizard_service import WIZARD_STEPS, wizard_step_payload

router = APIRouter(prefix="/api", tags=["wizard"])


@router.get("/jobs/{job_id}/wizard")
def get_wizard_step(
    job_id: str,
    step: str = Query("exact"),
    pending_only: bool = Query(True),
    db: Session = Depends(get_db),
) -> dict:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if step not in WIZARD_STEPS:
        raise HTTPException(status_code=400, detail=f"Unknown step. Use one of: {', '.join(WIZARD_STEPS)}")
    return wizard_step_payload(db, job_id, step, pending_only=pending_only)


@router.get("/jobs/{job_id}/suggestions/summary")
def get_suggestion_summary(job_id: str, db: Session = Depends(get_db)) -> dict[str, int]:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return suggestion_summary(db, job_id)


@router.post("/jobs/{job_id}/suggestions/apply")
def apply_suggestions(job_id: str, db: Session = Depends(get_db)) -> dict[str, int]:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return apply_accepted(db, job_id)


@router.post("/suggestions/bulk")
def bulk_suggestions(payload: BulkSuggestionUpdate, db: Session = Depends(get_db)) -> dict[str, int]:
    updated = 0
    for suggestion_id in payload.ids:
        item = db.get(Suggestion, suggestion_id)
        if item is None:
            continue
        update_suggestion(db, item, payload.status, payload.payload)
        updated += 1
    return {"updated": updated}


@router.post("/suggestions/undo")
def undo_suggestion_answers(payload: BulkIds, db: Session = Depends(get_db)) -> dict[str, int]:
    return undo_suggestions(db, payload.ids)


@router.put("/suggestions/{suggestion_id}", response_model=SuggestionOut)
def put_suggestion(suggestion_id: str, payload: SuggestionUpdate, db: Session = Depends(get_db)) -> Suggestion:
    item = db.get(Suggestion, suggestion_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    try:
        return update_suggestion(db, item, payload.status, payload.payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
