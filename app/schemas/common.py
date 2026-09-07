from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class JobOut(ORMModel):
    id: str
    status: str
    progress_step: str
    progress_pct: int
    original_filename: str
    row_count: int
    column_count: int
    source_columns: list[str] = Field(default_factory=list)
    mapping: dict[str, str | None] = Field(default_factory=dict)
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    uploaded_at: datetime
    completed_at: datetime | None = None


class UploadResponse(BaseModel):
    job: JobOut
    detected_mapping: dict[str, str | None]
    unmapped_columns: list[str]


class MappingUpdate(BaseModel):
    mapping: dict[str, str | None]


class ProductOut(ORMModel):
    id: str
    job_id: str
    source_row_id: int
    name: str | None = None
    normalized_name: str | None = None
    barcode: str | None = None
    shop_barcode: str | None = None
    original_barcode: str | None = None
    barcode_status: str
    barcode_version: int | None = None
    barcode_has_mixed: bool = False
    source_name: str | None = None
    brand: str | None = None
    normalized_brand: str | None = None
    category: str | None = None
    variant: str | None = None
    flavor: str | None = None
    size: str | None = None
    unit: str | None = None
    catalog_brand: str | None = None
    catalog_name: str | None = None
    catalog_size: str | None = None
    catalog_unit: str | None = None
    packaging: str | None = None
    price: float | None = None
    original_data: dict[str, Any] = Field(default_factory=dict)
    cleaning_status: str
    match_status: str | None = None
    confidence_score: float | None = None
    decision: str | None = None
    duplicate_group_id: str | None = None
    duplicate_reason: str | None = None
    duplicate_confidence: float | None = None
    record_status: str


class ProductListOut(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int


class ReviewReason(BaseModel):
    label: str
    ok: bool


class ReviewOut(ORMModel):
    id: str
    job_id: str
    product_a_id: str
    product_b_id: str
    name_score: float
    brand_match: float
    size_match: float
    variant_match: float
    packaging_match: float
    barcode_match: float
    overall_score: float
    recommendation: str
    reason: str | None = None
    reasons: list[ReviewReason] = Field(default_factory=list)
    status: str
    priority: int
    original_product_id: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    product_a: ProductOut | None = None
    product_b: ProductOut | None = None


class ReviewListOut(BaseModel):
    items: list[ReviewOut]
    total: int
    pending: int
    high_confidence: int
    medium_confidence: int
    low_confidence: int


class ReviewAction(BaseModel):
    reviewed_by: str = "reviewer"
    original_product_id: str | None = None


class ReviewOriginalPick(BaseModel):
    original_product_id: str
    reviewed_by: str = "reviewer"


class SuggestionUpdate(BaseModel):
    status: str
    payload: dict[str, Any] | None = None


class BulkSuggestionUpdate(BaseModel):
    ids: list[str]
    status: str
    payload: dict[str, Any] | None = None


class BulkIds(BaseModel):
    ids: list[str]


class BulkReviewAction(BaseModel):
    ids: list[str]
    action: str
    reviewed_by: str = "reviewer"


class SuggestionOut(BaseModel):
    id: str
    kind: str
    status: str
    target_product_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class CleaningLogOut(ORMModel):
    id: str
    product_id: str
    field: str
    original: str | None = None
    cleaned: str | None = None
    changes: list[str] = Field(default_factory=list)
    created_at: datetime


class StatisticsOut(BaseModel):
    job_id: str | None = None
    total_records: int = 0
    clean_records: int = 0
    exact_duplicates: int = 0
    possible_duplicates: int = 0
    auto_approved: int = 0
    pending_review: int = 0
    invalid_barcodes: int = 0
    missing_names: int = 0
    missing_prices: int = 0
    kept_separate: int = 0
    invalid_or_problematic: int = 0
    left_out_records: int = 0


class DuplicateGroupOut(BaseModel):
    duplicate_group_id: str
    reason: str | None = None
    confidence: float | None = None
    products: list[ProductOut]


class SettingsOut(BaseModel):
    auto_merge_threshold: int
    review_threshold: int
    weights: dict[str, float]
    unit_map: dict[str, str]
    packaging_terms: list[str]
    flavor_terms: list[str]
    brand_is_first_token: bool = True
    max_block_size: int = 150
    name_prefix_length: int = 8


class SettingsUpdate(BaseModel):
    auto_merge_threshold: int | None = None
    review_threshold: int | None = None
    weights: dict[str, float] | None = None
    unit_map: dict[str, str] | None = None
    packaging_terms: list[str] | None = None
    flavor_terms: list[str] | None = None
    brand_is_first_token: bool | None = None
    max_block_size: int | None = None
    name_prefix_length: int | None = None


class CatalogShopOut(BaseModel):
    id: str
    name: str
    slug: str


class StaffLoginRequest(BaseModel):
    identifier: str
    password: str
    shop_id: str | None = None


class StaffLoginUserOut(BaseModel):
    user_id: str
    shop_id: str
    actor_type: str
    role: str | None = None
    email: str | None = None
    phone: str | None = None
    display_name: str | None = None
    staff_login_code: int | None = None


class StaffLoginResponse(BaseModel):
    token: str
    user: StaffLoginUserOut
    shop: CatalogShopOut | None = None


class PublishRequest(BaseModel):
    shop_id: str
    dry_run: bool = False


class PublishErrorOut(BaseModel):
    row: int | None = None
    barcode: str | None = None
    message: str


class PublishResponse(BaseModel):
    shop_id: str
    preview_id: str | None = None
    succeeded: int
    failed: int
    activated: int
    skipped: int
    errors: list[PublishErrorOut] = Field(default_factory=list)


class PreviewRequest(BaseModel):
    shop_id: str


class PreviewRowOut(BaseModel):
    row_index: int
    status: str
    product_id: str | None = None
    existing: dict[str, Any] | None = None
    proposed: dict[str, Any]
    price_diff: dict[str, int] | None = None
    warnings: list[str] = Field(default_factory=list)


class PreviewResponse(BaseModel):
    preview_id: str
    expires_at: str
    total: int
    to_create: int
    to_update: int
    unchanged: int
    errors: int
    price_increases: int
    price_decreases: int
    rows: list[PreviewRowOut] = Field(default_factory=list)


class ConfirmRequest(BaseModel):
    shop_id: str
    preview_id: str
