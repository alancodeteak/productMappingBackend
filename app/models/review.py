from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db import Base


class ReviewItem(Base):
    __tablename__ = "review_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id"), index=True)
    product_a_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), index=True)
    product_b_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), index=True)
    name_score: Mapped[float] = mapped_column(Float, default=0)
    brand_match: Mapped[float] = mapped_column(Float, default=0)
    size_match: Mapped[float] = mapped_column(Float, default=0)
    variant_match: Mapped[float] = mapped_column(Float, default=0)
    packaging_match: Mapped[float] = mapped_column(Float, default=0)
    barcode_match: Mapped[float] = mapped_column(Float, default=0)
    overall_score: Mapped[float] = mapped_column(Float, default=0, index=True)
    recommendation: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reasons: Mapped[list | None] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    original_product_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    job = relationship("Job", back_populates="review_items")
    product_a = relationship("Product", foreign_keys=[product_a_id])
    product_b = relationship("Product", foreign_keys=[product_b_id])
