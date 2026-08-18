from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DATABASE_URL, ensure_data_dirs


class Base(DeclarativeBase):
    pass


ensure_data_dirs()

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()


def _migrate_sqlite_columns() -> None:
    if not DATABASE_URL.startswith("sqlite"):
        return
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    tables = inspector.get_table_names()
    alters: list[str] = []
    if "products" in tables:
        cols = {c["name"] for c in inspector.get_columns("products")}
        if "barcode_version" not in cols:
            alters.append("ALTER TABLE products ADD COLUMN barcode_version INTEGER")
        if "barcode_has_mixed" not in cols:
            alters.append("ALTER TABLE products ADD COLUMN barcode_has_mixed BOOLEAN DEFAULT 0")
        if "source_name" not in cols:
            alters.append("ALTER TABLE products ADD COLUMN source_name VARCHAR(1024)")
    if "review_items" in tables:
        cols = {c["name"] for c in inspector.get_columns("review_items")}
        if "original_product_id" not in cols:
            alters.append("ALTER TABLE review_items ADD COLUMN original_product_id VARCHAR(36)")
    if not alters:
        return
    with engine.begin() as conn:
        for statement in alters:
            conn.execute(text(statement))
