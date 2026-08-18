from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.catalog_db import get_catalog_db
from app.main import app
from app.models.job import Job
from app.models.product import Product
from app.services.publish_mapper import MappedPublishRow
from app.services.publish_service import PublishService, publish_service


def _make_job(db, job_id: str = "job-publish") -> Job:
    job = Job(
        id=job_id,
        status="COMPLETED",
        progress_step="done",
        progress_pct=100,
        original_filename="test.xlsx",
        stored_path="/tmp/test.xlsx",
        row_count=1,
        column_count=5,
    )
    db.add(job)
    db.commit()
    return job


def _make_product(db, job_id: str) -> Product:
    product = Product(
        job_id=job_id,
        source_row_id=0,
        name="Tata Salt 1kg",
        source_name="Tata Salt 1kg",
        barcode="8901491100111",
        original_barcode="8901491100111",
        barcode_status="VALID",
        price=28.0,
        record_status="ACTIVE",
    )
    db.add(product)
    db.commit()
    return product


def test_publish_service_writes_via_catalog_db(db):
    job = _make_job(db)
    _make_product(db, job.id)

    catalog = MagicMock()
    with patch("app.services.publish_service.upsert_shop_product") as upsert:
        upsert.return_value = {
            "action": "inserted",
            "shop_product_id": "sp-1",
            "global_product_id": "gp-1",
        }
        service = PublishService()
        result = service.publish_job(
            db,
            catalog,
            job.id,
            role="owner",
            shop_id="c0000001-0000-4000-8000-000000000001",
        )

    assert result["succeeded"] == 1
    assert result["activated"] == 1
    assert result["skipped"] == 0
    upsert.assert_called_once()
    catalog.commit.assert_called()


def test_list_auth_shops(client: TestClient):
    response = client.get("/api/auth/shops")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert "id" in data[0]
    assert "name" in data[0]


def test_publish_endpoint_requires_shop_id(client: TestClient, db):
    job = _make_job(db, "job-no-shop")

    def _catalog_db():
        yield MagicMock()

    app.dependency_overrides[get_catalog_db] = _catalog_db
    try:
        response = client.post(f"/api/jobs/{job.id}/publish", json={"dry_run": False})
    finally:
        app.dependency_overrides.pop(get_catalog_db, None)
    assert response.status_code == 422


def test_publish_endpoint_with_shop_id(client: TestClient, db):
    job = _make_job(db, "job-with-shop")
    catalog = MagicMock()
    catalog.execute.return_value.mappings.return_value.first.return_value = {
        "id": "c0000001-0000-4000-8000-000000000001",
        "status": "active",
    }

    def _catalog_db():
        yield catalog

    with patch.object(
        publish_service,
        "publish_job",
        return_value={
            "shop_id": "c0000001-0000-4000-8000-000000000001",
            "preview_id": None,
            "succeeded": 1,
            "failed": 0,
            "activated": 1,
            "skipped": 0,
            "errors": [],
        },
    ):
        app.dependency_overrides[get_catalog_db] = _catalog_db
        try:
            response = client.post(
                f"/api/jobs/{job.id}/publish",
                json={
                    "shop_id": "c0000001-0000-4000-8000-000000000001",
                    "dry_run": False,
                },
            )
        finally:
            app.dependency_overrides.pop(get_catalog_db, None)

    assert response.status_code == 200
    body = response.json()
    assert body["succeeded"] == 1
    assert body["activated"] == 1


def test_mapped_row_shape_for_db_upsert():
    mapped = MappedPublishRow(
        excel_row=1,
        row={
            "name": "Tata Salt 1kg",
            "slug": "tata-salt-1kg",
            "barcode": "8901491100111",
            "upc": "8901491100111",
            "baseUnit": "each",
            "unitSize": 1,
            "status": "active",
            "availability": "in_stock",
            "priceMinorPerUnit": 2800,
        },
    )
    assert mapped.row["priceMinorPerUnit"] == 2800
    assert mapped.row["barcode"] == "8901491100111"
