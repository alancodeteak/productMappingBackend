from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.common import SettingsOut, SettingsUpdate
from app.services.settings_service import get_settings_payload, update_settings_payload

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def get_settings(db: Session = Depends(get_db)) -> dict:
    return get_settings_payload(db)


@router.put("", response_model=SettingsOut)
def put_settings(payload: SettingsUpdate, db: Session = Depends(get_db)) -> dict:
    return update_settings_payload(db, payload.model_dump(exclude_none=True))
