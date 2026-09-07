from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
import httpx

from app.config import CATALOG_API_BASE_URL, CATALOG_SHOPS
from app.schemas.common import CatalogShopOut, StaffLoginRequest, StaffLoginResponse, StaffLoginUserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/shops", response_model=list[CatalogShopOut])
def list_shops() -> list[CatalogShopOut]:
    if not CATALOG_API_BASE_URL:
        return [CatalogShopOut(**shop) for shop in CATALOG_SHOPS]

    url = CATALOG_API_BASE_URL.rstrip("/") + "/v1/shops"
    try:
        response = httpx.get(url, timeout=20.0)
        response.raise_for_status()
        body = response.json()
    except Exception:
        return [CatalogShopOut(**shop) for shop in CATALOG_SHOPS]

    items: list[dict[str, Any]] = body.get("shops") if isinstance(body, dict) else []
    shops: list[CatalogShopOut] = []
    for row in items:
        if not isinstance(row, dict):
            continue
        shop_id = str(row.get("id") or "").strip()
        name = str(row.get("name") or "").strip()
        slug = str(row.get("slug") or "").strip()
        status = str(row.get("status") or "").strip().lower()
        if not shop_id or not name:
            continue
        # Keep only active shops for mapper login/upload workflow.
        if status and status != "active":
            continue
        shops.append(CatalogShopOut(id=shop_id, name=name, slug=slug or name.lower().replace(" ", "-")))

    return shops or [CatalogShopOut(**shop) for shop in CATALOG_SHOPS]


@router.post("/staff/login", response_model=StaffLoginResponse)
def staff_login(body: StaffLoginRequest) -> StaffLoginResponse:
    if not CATALOG_API_BASE_URL:
        raise HTTPException(status_code=500, detail="CATALOG_API_BASE_URL is not configured")

    url = CATALOG_API_BASE_URL.rstrip("/") + "/v1/auth/login"
    payload: dict[str, Any] = {
        "identifier": body.identifier,
        "password": body.password,
        "actorType": "staff",
    }
    if body.shop_id:
        payload["shopId"] = body.shop_id
    try:
        response = httpx.post(url, json=payload, timeout=20.0)
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as exc:
        content_type = (exc.response.headers.get("content-type") or "").lower()
        body_preview = (exc.response.text or "").strip()
        looks_like_html = "text/html" in content_type or body_preview.startswith("<!")
        if exc.response.status_code in {404, 502, 503} and looks_like_html:
            raise HTTPException(
                status_code=502,
                detail=(
                    "Admin API is not reachable at CATALOG_API_BASE_URL "
                    f"({CATALOG_API_BASE_URL}). Port 3000 is usually the admin "
                    "frontend (Next.js), not the API. Start "
                    "yaadro-ecommerce-admin-web-backend on port 3000 "
                    "and set CATALOG_API_BASE_URL=http://localhost:3000 in mapper .env."
                ),
            ) from exc
        detail = "Invalid credentials"
        try:
            payload = exc.response.json()
            if isinstance(payload, dict):
                detail = str(payload.get("error") or payload.get("code") or detail)
        except Exception:
            if looks_like_html:
                detail = (
                    "Admin auth server returned an unexpected HTML page. "
                    "Check CATALOG_API_BASE_URL points at the admin API, not the web UI."
                )
        raise HTTPException(status_code=exc.response.status_code, detail=detail) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not connect to admin auth server") from exc

    user_raw = data.get("user") if isinstance(data, dict) else None
    if not isinstance(user_raw, dict):
        raise HTTPException(status_code=502, detail="Invalid auth response from admin server")
    shop_raw = data.get("shop") if isinstance(data, dict) else None

    shop_out = None
    if isinstance(shop_raw, dict):
        shop_out = CatalogShopOut(
            id=str(shop_raw.get("id") or user_raw.get("shopId") or ""),
            name=str(shop_raw.get("name") or ""),
            slug=str(shop_raw.get("slug") or ""),
        )

    return StaffLoginResponse(
        token=str(data.get("token") or ""),
        user=StaffLoginUserOut(
            user_id=str(user_raw.get("userId") or ""),
            shop_id=str(user_raw.get("shopId") or ""),
            actor_type=str(user_raw.get("actorType") or "staff"),
            role=(str(user_raw.get("role")) if user_raw.get("role") is not None else None),
            email=(str(user_raw.get("email")) if user_raw.get("email") is not None else None),
            phone=(str(user_raw.get("phone")) if user_raw.get("phone") is not None else None),
            display_name=(str(user_raw.get("displayName")) if user_raw.get("displayName") is not None else None),
            staff_login_code=(
                int(user_raw.get("staffLoginCode"))
                if user_raw.get("staffLoginCode") is not None
                else None
            ),
        ),
        shop=shop_out,
    )
