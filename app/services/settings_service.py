from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.matching.rules import DEFAULT_SETTINGS, merge_settings
from app.models.settings import AppSettings


def get_settings_payload(db: Session) -> dict[str, Any]:
    row = db.get(AppSettings, 1)
    if row is None:
        row = AppSettings(id=1, payload=dict(DEFAULT_SETTINGS))
        db.add(row)
        db.commit()
        db.refresh(row)
    return merge_settings(row.payload)


def update_settings_payload(db: Session, updates: dict[str, Any]) -> dict[str, Any]:
    current = get_settings_payload(db)
    merged = merge_settings({**current, **{k: v for k, v in updates.items() if v is not None}})
    row = db.get(AppSettings, 1)
    if row is None:
        row = AppSettings(id=1, payload=merged)
        db.add(row)
    else:
        row.payload = merged
        row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return merge_settings(row.payload)
