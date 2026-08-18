from __future__ import annotations

from collections.abc import Generator

from fastapi import HTTPException, status
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import CATALOG_DATABASE_URL

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def catalog_configured() -> bool:
    return bool(CATALOG_DATABASE_URL)


def get_catalog_engine() -> Engine:
    global _engine, _SessionLocal
    if not CATALOG_DATABASE_URL:
        raise RuntimeError("CATALOG_DATABASE_URL is not configured")
    if _engine is None:
        _engine = create_engine(
            CATALOG_DATABASE_URL,
            pool_pre_ping=True,
            future=True,
        )
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    return _engine


def get_catalog_session() -> Session:
    get_catalog_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


def get_catalog_db() -> Generator[Session, None, None]:
    if not catalog_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CATALOG_DATABASE_URL is not configured",
        )
    session = get_catalog_session()
    try:
        yield session
    finally:
        session.close()
