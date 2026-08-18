from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.product import Product
from app.schemas.common import DuplicateGroupOut

router = APIRouter(prefix="/api/duplicates", tags=["duplicates"])


@router.get("", response_model=list[DuplicateGroupOut])
def list_duplicates(
    job_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[DuplicateGroupOut]:
    query = db.query(Product).filter(Product.duplicate_group_id.isnot(None))
    if job_id:
        query = query.filter(Product.job_id == job_id)
    products = query.all()
    grouped: dict[str, list[Product]] = defaultdict(list)
    for product in products:
        grouped[product.duplicate_group_id].append(product)
    return [
        DuplicateGroupOut(
            duplicate_group_id=group_id,
            reason=items[0].duplicate_reason,
            confidence=items[0].duplicate_confidence,
            products=items,
        )
        for group_id, items in grouped.items()
        if len(items) > 1
    ]
