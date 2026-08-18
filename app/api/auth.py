from __future__ import annotations

from fastapi import APIRouter

from app.config import CATALOG_SHOPS
from app.schemas.common import CatalogShopOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/shops", response_model=list[CatalogShopOut])
def list_shops() -> list[CatalogShopOut]:
    return [CatalogShopOut(**shop) for shop in CATALOG_SHOPS]
