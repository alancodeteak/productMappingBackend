from __future__ import annotations

from typing import Any

import httpx

from app.config import CATALOG_API_BASE_URL, CATALOG_API_TOKEN
from app.services.publish_mapper import MappedPublishRow

BATCH_SIZE = 5000


def _not_configured() -> bool:
    return not CATALOG_API_BASE_URL or not CATALOG_API_TOKEN


def send_rows_to_admin(
    rows: list[MappedPublishRow],
    shop_id: str,
    token: str | None = None,
) -> dict[str, Any]:
    """Send mapped product rows to the admin server bulk-upsert endpoint.

    Splits into batches of BATCH_SIZE. Continues on batch failure and
    records per-row errors. Returns the same summary shape used by the
    rest of the publish pipeline.
    """
    auth_token = (token or "").strip() or CATALOG_API_TOKEN

    if not CATALOG_API_BASE_URL or not auth_token:
        missing = []
        if not CATALOG_API_BASE_URL:
            missing.append("CATALOG_API_BASE_URL")
        if not auth_token:
            missing.append("staff login token")
        return {
            "succeeded": 0,
            "failed": len(rows),
            "activated": 0,
            "errors": [
                {
                    "row": None,
                    "barcode": None,
                    "message": (
                        "Cannot publish: missing "
                        + " and ".join(missing)
                        + ". Log in with staff code + password in the header, then try Publish again."
                    ),
                }
            ],
        }

    url = CATALOG_API_BASE_URL.rstrip("/") + "/v1/catalog/admin/products/bulk-upsert"
    headers = {
        "Authorization": f"Bearer {auth_token}",
        "X-Shop-Id": shop_id,
        "Content-Type": "application/json",
    }

    succeeded = 0
    failed = 0
    activated = 0
    errors: list[dict[str, Any]] = []

    batches = [rows[i : i + BATCH_SIZE] for i in range(0, len(rows), BATCH_SIZE)]

    for batch in batches:
        payload_rows = [item.row for item in batch]
        try:
            resp = httpx.post(
                url,
                headers=headers,
                json={"rows": payload_rows},
                timeout=120.0,
            )
        except httpx.RequestError as exc:
            # Network-level error — mark every row in the batch as failed.
            failed += len(batch)
            errors.append(
                {
                    "row": None,
                    "barcode": None,
                    "message": f"Network error sending batch: {exc}",
                }
            )
            continue

        if resp.status_code not in (200, 201):
            failed += len(batch)
            try:
                detail = resp.json().get("error") or resp.text[:200]
            except Exception:
                detail = resp.text[:200]
            errors.append(
                {
                    "row": None,
                    "barcode": None,
                    "message": f"Admin server error {resp.status_code}: {detail}",
                }
            )
            continue

        try:
            body = resp.json()
            results = body.get("results") or []
            summary = body.get("summary") or {}
        except Exception:
            failed += len(batch)
            errors.append(
                {
                    "row": None,
                    "barcode": None,
                    "message": "Admin server returned non-JSON response",
                }
            )
            continue

        batch_succeeded = int(summary.get("succeeded", 0))
        batch_failed = int(summary.get("failed", 0))
        succeeded += batch_succeeded
        failed += batch_failed
        activated += batch_succeeded

        for i, result in enumerate(results):
            if isinstance(result, dict) and not result.get("ok", True):
                source_row = batch[i] if i < len(batch) else None
                errors.append(
                    {
                        "row": source_row.excel_row if source_row else None,
                        "barcode": source_row.row.get("barcode") if source_row else None,
                        "message": result.get("message") or result.get("code") or "Row failed",
                    }
                )

    return {
        "succeeded": succeeded,
        "failed": failed,
        "activated": activated,
        "errors": errors,
    }


def send_preview_to_admin(
    rows: list[MappedPublishRow],
    shop_id: str,
    token: str | None = None,
) -> dict[str, Any]:
    """POST rows to the admin preview endpoint. Returns the full admin response."""
    auth_token = (token or "").strip() or CATALOG_API_TOKEN

    if not CATALOG_API_BASE_URL or not auth_token:
        return {"error": "Cannot preview: log in with staff code + password in the header first."}

    url = CATALOG_API_BASE_URL.rstrip("/") + "/v1/catalog/admin/products/bulk-upsert/preview"
    headers = {
        "Authorization": f"Bearer {auth_token}",
        "X-Shop-Id": shop_id,
        "Content-Type": "application/json",
    }

    payload_rows = [item.row for item in rows]
    try:
        resp = httpx.post(url, headers=headers, json={"rows": payload_rows}, timeout=120.0)
    except httpx.RequestError as exc:
        return {"error": f"Network error sending preview: {exc}"}

    if resp.status_code not in (200, 201):
        try:
            detail = resp.json().get("error") or resp.text[:200]
        except Exception:
            detail = resp.text[:200]
        return {"error": f"Admin server error {resp.status_code}: {detail}"}

    try:
        return resp.json()
    except Exception:
        return {"error": "Admin server returned non-JSON response"}


def confirm_preview_to_admin(
    rows: list[MappedPublishRow],
    shop_id: str,
    preview_id: str,
    token: str | None = None,
) -> dict[str, Any]:
    """POST rows + previewId to the admin bulk-upsert commit endpoint."""
    auth_token = (token or "").strip() or CATALOG_API_TOKEN

    if not CATALOG_API_BASE_URL or not auth_token:
        return {
            "succeeded": 0,
            "failed": len(rows),
            "activated": 0,
            "errors": [{"row": None, "barcode": None, "message": "Cannot confirm: log in with staff code + password first."}],
        }

    url = CATALOG_API_BASE_URL.rstrip("/") + "/v1/catalog/admin/products/bulk-upsert"
    headers = {
        "Authorization": f"Bearer {auth_token}",
        "X-Shop-Id": shop_id,
        "Content-Type": "application/json",
    }

    payload_rows = [item.row for item in rows]
    try:
        resp = httpx.post(
            url,
            headers=headers,
            json={"rows": payload_rows, "previewId": preview_id, "confirm": True},
            timeout=120.0,
        )
    except httpx.RequestError as exc:
        return {
            "succeeded": 0,
            "failed": len(rows),
            "activated": 0,
            "errors": [{"row": None, "barcode": None, "message": f"Network error: {exc}"}],
        }

    if resp.status_code not in (200, 201):
        try:
            detail = resp.json().get("error") or resp.text[:200]
        except Exception:
            detail = resp.text[:200]
        return {
            "succeeded": 0,
            "failed": len(rows),
            "activated": 0,
            "errors": [{"row": None, "barcode": None, "message": f"Admin server error {resp.status_code}: {detail}"}],
        }

    try:
        body = resp.json()
        summary = body.get("summary") or {}
        results = body.get("results") or []
    except Exception:
        return {
            "succeeded": 0,
            "failed": len(rows),
            "activated": 0,
            "errors": [{"row": None, "barcode": None, "message": "Admin server returned non-JSON response"}],
        }

    errors: list[dict[str, Any]] = []
    for i, result in enumerate(results):
        if isinstance(result, dict) and not result.get("ok", True):
            source_row = rows[i] if i < len(rows) else None
            errors.append({
                "row": source_row.excel_row if source_row else None,
                "barcode": source_row.row.get("barcode") if source_row else None,
                "message": result.get("message") or result.get("code") or "Row failed",
            })

    succeeded = int(summary.get("succeeded", 0))
    return {
        "succeeded": succeeded,
        "failed": int(summary.get("failed", 0)),
        "activated": succeeded,
        "errors": errors,
    }
