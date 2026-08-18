from __future__ import annotations

from app.models.product import Product


def make_product(**kwargs) -> Product:
    defaults = {
        "id": kwargs.get("id", "p1"),
        "job_id": "job",
        "source_row_id": 1,
        "barcode_status": "MISSING",
        "record_status": "ACTIVE",
    }
    defaults.update(kwargs)
    return Product(**defaults)
