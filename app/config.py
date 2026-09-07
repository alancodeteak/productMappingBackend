from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_CATALOG_SHOPS = [
    {
        "id": "c0000001-0000-4000-8000-000000000001",
        "name": "GreenLeaf Mumbai",
        "slug": "greenleaf-mumbai",
    },
    {
        "id": "a1111111-1111-4111-8111-111111111101",
        "name": "Market Fresh Demo",
        "slug": "marketfresh-demo",
    },
]

BACKEND_ROOT = Path(__file__).resolve().parents[1]
_maybe_monorepo_root = Path(__file__).resolve().parents[2]
PROJECT_ROOT = (
    _maybe_monorepo_root
    if (_maybe_monorepo_root / "frontend").is_dir()
    else BACKEND_ROOT
)
DATA_DIR = Path(os.getenv("DATA_DIR", PROJECT_ROOT / "data"))
UPLOADS_DIR = DATA_DIR / "uploads"
PROCESSED_DIR = DATA_DIR / "processed"
EXPORTS_DIR = DATA_DIR / "exports"

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}",
)

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", 50 * 1024 * 1024))
ALLOWED_EXTENSIONS = {".xlsx", ".xls", ".csv"}
# Upload mapping screen only — full sheet is still processed on Start cleaning.
PREVIEW_ROWS = 100
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

# Shop catalog Postgres (publish). Keep separate from local SQLite workbench DB.
CATALOG_DATABASE_URL = os.getenv("CATALOG_DATABASE_URL", "").strip()

# Admin server HTTP API (used to send clean products via bulk-upsert).
CATALOG_API_BASE_URL = os.getenv("CATALOG_API_BASE_URL", "").strip()
# Staff JWT (owner/admin/manager role) for the target shop.
CATALOG_API_TOKEN = os.getenv("CATALOG_API_TOKEN", "").strip()


def _parse_catalog_shops() -> list[dict[str, str]]:
    raw = os.getenv("CATALOG_SHOPS", "").strip()
    if not raw:
        return DEFAULT_CATALOG_SHOPS
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return DEFAULT_CATALOG_SHOPS
    if not isinstance(parsed, list):
        return DEFAULT_CATALOG_SHOPS
    shops: list[dict[str, str]] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        shop_id = str(item.get("id") or "").strip()
        name = str(item.get("name") or "").strip()
        slug = str(item.get("slug") or "").strip()
        if shop_id and name:
            shops.append({"id": shop_id, "name": name, "slug": slug or name.lower().replace(" ", "-")})
    return shops or DEFAULT_CATALOG_SHOPS


CATALOG_SHOPS = _parse_catalog_shops()


def ensure_data_dirs() -> None:
    for path in (DATA_DIR, UPLOADS_DIR, PROCESSED_DIR, EXPORTS_DIR):
        path.mkdir(parents=True, exist_ok=True)
