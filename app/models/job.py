from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db import Base


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status: Mapped[str] = mapped_column(String(32), default="UPLOAD", index=True)
    progress_step: Mapped[str] = mapped_column(String(64), default="uploaded")
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    original_filename: Mapped[str] = mapped_column(String(512))
    stored_path: Mapped[str] = mapped_column(String(1024))
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    column_count: Mapped[int] = mapped_column(Integer, default=0)
    source_columns: Mapped[list | None] = mapped_column(JSON, default=list)
    mapping: Mapped[dict | None] = mapped_column(JSON, default=dict)
    preview_rows: Mapped[list | None] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    products = relationship("Product", back_populates="job", cascade="all, delete-orphan")
    review_items = relationship("ReviewItem", back_populates="job", cascade="all, delete-orphan")
    cleaning_logs = relationship("CleaningLog", back_populates="job", cascade="all, delete-orphan")
    suggestions = relationship("Suggestion", back_populates="job", cascade="all, delete-orphan")
