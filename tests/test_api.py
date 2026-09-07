from __future__ import annotations

from pathlib import Path

SAMPLE = Path(__file__).parent / "fixtures" / "sample_products.csv"


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_settings_roundtrip(client):
    current = client.get("/api/settings").json()
    assert current["auto_merge_threshold"] == 95
    updated = client.put("/api/settings", json={"auto_merge_threshold": 97, "weights": {"name": 45}}).json()
    assert updated["auto_merge_threshold"] == 97
    assert updated["weights"]["name"] == 45


def test_upload_process_review_export(client):
    with SAMPLE.open("rb") as handle:
        upload = client.post("/api/files/upload", files={"file": ("sample.csv", handle, "text/csv")})
    assert upload.status_code == 200
    body = upload.json()
    job_id = body["job"]["id"]
    assert body["detected_mapping"]["name"] == "Product Name"
    assert body["detected_mapping"]["barcode"] == "Barcode"

    mapped = client.put(f"/api/jobs/{job_id}/mapping", json={"mapping": body["detected_mapping"]})
    assert mapped.status_code == 200

    processed = client.post(f"/api/jobs/{job_id}/process")
    assert processed.status_code == 200

    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] in {"COMPLETED", "REVIEW_READY", "FAILED"}
    assert job["status"] != "FAILED"

    products = client.get("/api/products", params={"job_id": job_id, "page_size": 100}).json()
    assert products["total"] >= 8
    names = {item["normalized_name"] for item in products["items"] if item["normalized_name"]}
    assert "HORLICKS CLASSIC MALT 500G" in names

    versioned = next(
        (item for item in products["items"] if item.get("original_barcode") and ": 1" in item["original_barcode"]),
        None,
    )
    assert versioned is not None
    assert versioned["barcode"] == "8901030986307"
    assert versioned["shop_barcode"] == "8901030986307 : 1"
    assert versioned["barcode_version"] == 1

    stats = client.get(f"/api/jobs/{job_id}/statistics").json()
    assert stats["total_records"] == products["total"]

    reviews = client.get("/api/reviews", params={"job_id": job_id}).json()
    if reviews["items"]:
        review_id = reviews["items"][0]["id"]
        detail = client.get(f"/api/reviews/{review_id}").json()
        assert detail["reasons"]
        missing_original = client.post(f"/api/reviews/{review_id}/approve")
        assert missing_original.status_code == 400
        approved = client.post(
            f"/api/reviews/{review_id}/original",
            json={"original_product_id": detail["product_a_id"]},
        )
        assert approved.status_code == 200
        rejected_list = client.get("/api/reviews", params={"job_id": job_id}).json()
        if len(rejected_list["items"]) > 1:
            other = rejected_list["items"][1]["id"]
            assert client.post(f"/api/reviews/{other}/reject").status_code == 200

    exported = client.get("/api/export/cleaned", params={"job_id": job_id})
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument")

    deleted = client.delete(f"/api/jobs/{job_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True}
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.get("/api/products", params={"job_id": job_id}).json()["total"] == 0
