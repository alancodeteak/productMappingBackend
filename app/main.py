from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.duplicates import router as duplicates_router
from app.api.export import router as export_router
from app.api.files import router as files_router
from app.api.jobs import router as jobs_router
from app.api.products import router as products_router
from app.api.publish import router as publish_router
from app.api.reviews import router as reviews_router
from app.api.settings import router as settings_router
from app.api.wizard import router as wizard_router
from app.config import CORS_ORIGINS, ensure_data_dirs
from app.db import init_db

app = FastAPI(
    title="Product Data Quality Workbench",
    version="0.1.0",
    description="Clean, match, and review messy product catalogs without unsafe auto-merges.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(files_router)
app.include_router(auth_router)
app.include_router(jobs_router)
app.include_router(publish_router)
app.include_router(products_router)
app.include_router(reviews_router)
app.include_router(duplicates_router)
app.include_router(export_router)
app.include_router(settings_router)
app.include_router(dashboard_router)
app.include_router(wizard_router)


@app.on_event("startup")
def on_startup() -> None:
    ensure_data_dirs()
    init_db()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
