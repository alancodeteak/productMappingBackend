from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db import Base

SUGGESTION_PENDING = "PENDING"
SUGGESTION_ACCEPTED = "ACCEPTED"
SUGGESTION_REJECTED = "REJECTED"
SUGGESTION_APPLIED = "APPLIED"

KIND_ORIGINAL_PICK = "ORIGINAL_PICK"
KIND_BARCODE_VERSION = "BARCODE_VERSION"
KIND_BARCODE_DIFF = "BARCODE_DIFF"
KIND_UNIDENTIFIED = "UNIDENTIFIED"
KIND_UNIT = "UNIT"
KIND_BRAND = "BRAND"
KIND_LEADING_SYMBOL = "LEADING_SYMBOL"

STEP_KINDS = {
    "exact": {KIND_ORIGINAL_PICK},
    "barcode_version": {KIND_BARCODE_VERSION},
    "barcode_diff": {KIND_BARCODE_DIFF},
    "leading_symbols": {KIND_LEADING_SYMBOL},
    "units": {KIND_UNIT},
    "brands": {KIND_BRAND},
    "unidentified": {KIND_UNIDENTIFIED},
}

VISIBLE_KINDS = {
    KIND_ORIGINAL_PICK,
    KIND_BARCODE_VERSION,
    KIND_BARCODE_DIFF,
    KIND_LEADING_SYMBOL,
    KIND_UNIT,
    KIND_BRAND,
    KIND_UNIDENTIFIED,
}


class Suggestion(Base):
    __tablename__ = "suggestions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default=SUGGESTION_PENDING, index=True)
    target_product_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("products.id"), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    job = relationship("Job", back_populates="suggestions")
