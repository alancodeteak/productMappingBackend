from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DATABASE_URL, ensure_data_dirs


class Base(DeclarativeBase):
    pass


ensure_data_dirs()

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {"connect_timeout": 10}
_engine_kwargs: dict = {"connect_args": connect_args, "future": True}
if not DATABASE_URL.startswith("sqlite"):
    # Supabase pooler (pgbouncer) resets session-level settings between
    # transactions, so we use SQLAlchemy's creator hook to set search_path
    # on every new connection via a SET LOCAL that survives the checkout.
    from sqlalchemy import event as _sa_event

    def _make_engine():
        _engine = create_engine(DATABASE_URL, **_engine_kwargs)

        @_sa_event.listens_for(_engine, "checkout")
        def _set_schema(dbapi_conn, _record, _proxy):
            cursor = dbapi_conn.cursor()
            cursor.execute("SET search_path TO mapper, public")
            cursor.close()

        return _engine

    engine = _make_engine()
else:
    engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401

    # For Postgres with search_path=mapper, ensure the schema exists before
    # creating tables (create_all targets whichever schema is on the path).
    if not DATABASE_URL.startswith("sqlite"):
        from sqlalchemy import text

        with engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS mapper"))

    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()
    _migrate_postgres_columns()


def _migrate_postgres_columns() -> None:
    if DATABASE_URL.startswith("sqlite"):
        return
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    tables = inspector.get_table_names()
    alters: list[str] = []
    if "products" in tables:
        cols = {c["name"] for c in inspector.get_columns("products")}
        if "shop_barcode" not in cols:
            alters.append("ALTER TABLE products ADD COLUMN IF NOT EXISTS shop_barcode VARCHAR(64)")
    if not alters:
        return
    with engine.begin() as conn:
        for statement in alters:
            conn.execute(text(statement))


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
        if "shop_barcode" not in cols:
            alters.append("ALTER TABLE products ADD COLUMN shop_barcode VARCHAR(64)")
    if "review_items" in tables:
        cols = {c["name"] for c in inspector.get_columns("review_items")}
        if "original_product_id" not in cols:
            alters.append("ALTER TABLE review_items ADD COLUMN original_product_id VARCHAR(36)")
    if not alters:
        return
    with engine.begin() as conn:
        for statement in alters:
            conn.execute(text(statement))
