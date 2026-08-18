from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config import CATALOG_API_BASE_URL, CATALOG_API_TIMEOUT_SECONDS


class CatalogApiError(Exception):
    def __init__(self, status_code: int, code: str | None, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


def _extract_error(response: httpx.Response) -> CatalogApiError:
    detail = response.text
    code: str | None = None
    try:
        payload = response.json()
        if isinstance(payload, dict):
            code = payload.get("code") or payload.get("error")
            detail = (
                payload.get("message")
                or payload.get("error")
                or payload.get("detail")
                or response.text
            )
            if isinstance(detail, dict):
                detail = detail.get("message") or str(detail)
    except Exception:
        pass
    return CatalogApiError(response.status_code, code, str(detail))


def _raise_http(exc: CatalogApiError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


class CatalogApiClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        self.base_url = (base_url or CATALOG_API_BASE_URL).rstrip("/")
        self.timeout = timeout if timeout is not None else CATALOG_API_TIMEOUT_SECONDS

    async def login(self, shop_id: str, identifier: str, password: str) -> dict[str, Any]:
        payload = {
            "shopId": shop_id,
            "identifier": identifier,
            "password": password,
            "actorType": "staff",
        }
        async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout) as client:
            response = await client.post("/v1/auth/login", json=payload)
        if response.status_code >= 400:
            _raise_http(_extract_error(response))
        return response.json()

    async def bulk_preview(self, token: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
        payload = {"mode": "upsert", "rows": rows}
        async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout) as client:
            response = await client.post(
                "/v1/catalog/admin/products/bulk-upsert/preview",
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
            )
        if response.status_code >= 400:
            _raise_http(_extract_error(response))
        return response.json()

    async def bulk_upsert(
        self,
        token: str,
        rows: list[dict[str, Any]],
        *,
        preview_id: str | None = None,
        confirm: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"rows": rows}
        if preview_id:
            payload["previewId"] = preview_id
            payload["confirm"] = confirm
        async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout) as client:
            response = await client.post(
                "/v1/catalog/admin/products/bulk-upsert",
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
            )
        if response.status_code >= 400:
            _raise_http(_extract_error(response))
        return response.json()

    async def patch_product(self, token: str, product_id: str, body: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout) as client:
            response = await client.patch(
                f"/v1/catalog/products/{product_id}",
                json=body,
                headers={"Authorization": f"Bearer {token}"},
            )
        if response.status_code >= 400:
            _raise_http(_extract_error(response))
        return response.json()


catalog_api_client = CatalogApiClient()
