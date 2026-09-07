from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id"), index=True)
    source_row_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    normalized_name: Mapped[str | None] = mapped_column(String(1024), nullable=True, index=True)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    shop_barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_barcode: Mapped[str | None] = mapped_column(String(256), nullable=True)
    barcode_status: Mapped[str] = mapped_column(String(32), default="MISSING", index=True)
    barcode_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    barcode_has_mixed: Mapped[bool] = mapped_column(Boolean, default=False)
    source_name: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(256), nullable=True)
    normalized_brand: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String(256), nullable=True)
    variant: Mapped[str | None] = mapped_column(String(256), nullable=True)
    flavor: Mapped[str | None] = mapped_column(String(256), nullable=True)
    size: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    packaging: Mapped[str | None] = mapped_column(String(64), nullable=True)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    original_data: Mapped[dict | None] = mapped_column(JSON, default=dict)
    cleaning_status: Mapped[str] = mapped_column(String(32), default="CLEANED")
    match_status: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    decision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duplicate_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    duplicate_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    duplicate_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    record_status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    job = relationship("Job", back_populates="products")
    cleaning_logs = relationship("CleaningLog", back_populates="product", cascade="all, delete-orphan")

    @property
    def catalog_brand(self) -> str | None:
        from app.services.catalog_fields import catalog_fields

        return catalog_fields(self).brand

    @property
    def catalog_name(self) -> str | None:
        from app.services.catalog_fields import catalog_fields

        return catalog_fields(self).product_name

    @property
    def catalog_size(self) -> str | None:
        from app.services.catalog_fields import catalog_fields

        return catalog_fields(self).size

    @property
    def catalog_unit(self) -> str | None:
        from app.services.catalog_fields import catalog_fields

        return catalog_fields(self).unit
