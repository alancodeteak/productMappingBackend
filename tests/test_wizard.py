from __future__ import annotations

from pathlib import Path

from app.matching.rules import MATCH_EXACT_DUPLICATE
from app.models.job import Job
from app.models.suggestion import (
    KIND_BARCODE_DIFF,
    KIND_LEADING_SYMBOL,
    KIND_ORIGINAL_PICK,
    KIND_UNIDENTIFIED,
    SUGGESTION_ACCEPTED,
    SUGGESTION_REJECTED,
    Suggestion,
)
from app.services.suggestion_service import apply_accepted
from app.services.clean_query import is_plain_ok_product
from app.services.wizard_service import (
    WIZARD_STEPS,
    barcode_bucket,
    ensure_attribute_suggestions,
    ensure_leading_symbol_suggestions,
    generate_suggestions,
    name_case_bucket,
    trim_leading_symbols,
    unidentified_reasons,
)
from tests.helpers import make_product

VERSIONED = Path(__file__).parent / "fixtures" / "versioned_products.csv"


def test_barcode_buckets():
    numeric13 = make_product(id="a", barcode="8901030986307", original_barcode="8901030986307", barcode_has_mixed=False)
    numeric12 = make_product(id="b", barcode="890103098630", original_barcode="890103098630", barcode_has_mixed=False)
    versioned = make_product(
        id="c",
        barcode="8901030986307",
        original_barcode="8901030986307 : 2",
        barcode_version=2,
        barcode_has_mixed=False,
    )
    mixed = make_product(id="d", barcode="8901030986307", original_barcode="ABC8901030986307", barcode_has_mixed=True)
    other = make_product(id="e", barcode="12345", original_barcode="12345", barcode_has_mixed=False)
    assert barcode_bucket(numeric13) == "barcode_13"
    assert barcode_bucket(numeric12) == "barcode_12"
    assert barcode_bucket(versioned) == "barcode_version"
    assert barcode_bucket(mixed) == "barcode_mixed"
    assert barcode_bucket(other) == "barcode_other"


def test_name_case_buckets():
    upper = make_product(id="a", source_name="HORLICKS CLASSIC MALT 500G")
    lower = make_product(id="b", source_name="horlicks classic malt 500g")
    mixed = make_product(id="c", source_name="Horlicks Classic Malt 500G")
    assert name_case_bucket(upper) == "names_upper"
    assert name_case_bucket(lower) == "names_lower"
    assert name_case_bucket(mixed) == "names_lower"


def test_trim_leading_symbols_keeps_letter_or_number():
    assert trim_leading_symbols("# APPLE JUICE") == "APPLE JUICE"
    assert trim_leading_symbols("- 7UP 500ML") == "7UP 500ML"
    assert trim_leading_symbols("APPLE JUICE") == "APPLE JUICE"
    assert trim_leading_symbols("7UP 500ML") == "7UP 500ML"
    assert trim_leading_symbols("---") is None


def test_leading_symbol_suggestion_applies_cleaned_name(db):
    db.add(Job(id="job", original_filename="t.csv", stored_path="/tmp/t.csv", status="COMPLETED"))
    product = make_product(
        id="symbol-name",
        job_id="job",
        name="# APPLE JUICE",
        normalized_name="# APPLE JUICE",
    )
    db.add(product)
    db.commit()

    ensure_leading_symbol_suggestions(db, "job", [product])
    suggestion = db.query(Suggestion).filter(Suggestion.kind == KIND_LEADING_SYMBOL).one()
    suggestion.status = SUGGESTION_ACCEPTED
    db.commit()

    apply_accepted(db, "job")
    db.refresh(product)
    assert product.name == "APPLE JUICE"
    assert product.normalized_name == "APPLE JUICE"
    assert product.source_name == "APPLE JUICE"


def test_size_suggestions_group_common_measurements_only(db):
    db.add(Job(id="job", original_filename="t.csv", stored_path="/tmp/t.csv", status="COMPLETED"))
    products = [
        make_product(id="a", job_id="job", name="JUICE A 200ML", normalized_name="JUICE A 200ML", size="200", unit="ML"),
        make_product(id="b", job_id="job", name="JUICE B 200ML", normalized_name="JUICE B 200ML", size="200", unit="ML"),
        make_product(id="c", job_id="job", name="UNIQUE 330ML", normalized_name="UNIQUE 330ML", size="330", unit="ML"),
        make_product(
            id="bad",
            job_id="job",
            name="ANANDAM BULLET",
            normalized_name="ANANDAM BULLET",
            size="ANANDAM",
            unit="BULLET",
        ),
    ]
    db.add_all(products)
    db.commit()

    ensure_attribute_suggestions(db, "job", products)
    suggestions = db.query(Suggestion).filter(Suggestion.kind == "UNIT").all()
    assert len(suggestions) == 1
    assert suggestions[0].payload["label"] == "200ML"
    assert set(suggestions[0].payload["member_ids"]) == {"a", "b"}


def test_exact_group_stays_active_until_apply(db):
    db.add(Job(id="job", original_filename="t.csv", stored_path="/tmp/t.csv", status="COMPLETED"))
    db.commit()
    a = make_product(
        id="a",
        job_id="job",
        normalized_name="HORLICKS CLASSIC MALT 500G",
        name="HORLICKS CLASSIC MALT 500G",
        barcode="8901030986307",
        original_barcode="8901030986307 : 1",
        barcode_version=1,
        match_status=MATCH_EXACT_DUPLICATE,
        duplicate_group_id="g1",
        record_status="ACTIVE",
    )
    b = make_product(
        id="b",
        job_id="job",
        source_row_id=2,
        normalized_name="HORLICKS CLASSIC MALT 500G",
        name="HORLICKS CLASSIC MALT 500G",
        barcode="8901030986307",
        original_barcode="8901030986307 : 2",
        barcode_version=2,
        match_status=MATCH_EXACT_DUPLICATE,
        duplicate_group_id="g1",
        record_status="ACTIVE",
    )
    db.add_all([a, b])
    db.commit()
    generate_suggestions(db, "job", [a, b])
    db.commit()
    suggestion = db.query(Suggestion).filter(Suggestion.kind == KIND_ORIGINAL_PICK).one()
    suggestion.status = SUGGESTION_ACCEPTED
    payload = dict(suggestion.payload or {})
    payload["original_product_id"] = "a"
    suggestion.payload = payload
    db.commit()

    apply_accepted(db, "job")
    db.refresh(a)
    db.refresh(b)
    assert a.record_status == "ACTIVE"
    assert a.name == "HORLICKS CLASSIC MALT 500G"
    assert a.barcode_version == 2
    assert a.barcode == "8901030986307"
    assert b.record_status == "DUPLICATE"
    assert b.id  # other row remains


def test_wizard_api_and_original_required(client):
    with VERSIONED.open("rb") as handle:
        upload = client.post("/api/files/upload", files={"file": ("versioned.csv", handle, "text/csv")})
    job_id = upload.json()["job"]["id"]
    mapping = upload.json()["detected_mapping"]
    client.put(f"/api/jobs/{job_id}/mapping", json={"mapping": mapping})
    processed = client.post(f"/api/jobs/{job_id}/process")
    assert processed.status_code == 200
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] != "FAILED"

    wizard = client.get(f"/api/jobs/{job_id}/wizard", params={"step": "exact"}).json()
    assert wizard["step"] == "exact"
    assert wizard["steps"] == WIZARD_STEPS
    assert wizard["groups"]

    version_step = client.get(f"/api/jobs/{job_id}/wizard", params={"step": "barcode_version"}).json()
    assert version_step["step"] == "barcode_version"

    mixed_step = client.get(f"/api/jobs/{job_id}/wizard", params={"step": "barcode_mixed"}).json()
    assert mixed_step["step"] == "barcode_mixed"

    diff_step = client.get(f"/api/jobs/{job_id}/wizard", params={"step": "barcode_diff"}).json()
    assert diff_step["step"] == "barcode_diff"

    unidentified = client.get(f"/api/jobs/{job_id}/wizard", params={"step": "unidentified"}).json()
    assert unidentified["step"] == "unidentified"
    assert "products" in unidentified

    brands = client.get(f"/api/jobs/{job_id}/wizard", params={"step": "brands"}).json()
    assert brands["step"] == "brands"

    units = client.get(f"/api/jobs/{job_id}/wizard", params={"step": "units"}).json()
    assert units["step"] == "units"

    group = wizard["groups"][0]
    suggestion_id = group["suggestion"]["id"]
    original_id = group["products"][0]["id"]
    updated = client.put(
        f"/api/suggestions/{suggestion_id}",
        json={"status": "ACCEPTED", "payload": {"original_product_id": original_id}},
    )
    assert updated.status_code == 200

    applied = client.post(f"/api/jobs/{job_id}/suggestions/apply").json()
    assert applied["applied"] >= 1

    product = client.get(f"/api/products/{original_id}").json()
    assert product["record_status"] == "ACTIVE"

    clean = client.get("/api/export/clean-list", params={"job_id": job_id})
    assert clean.status_code == 200


def test_unapplied_exact_duplicates_are_left_out(db):
    db.add(Job(id="job", original_filename="t.csv", stored_path="/tmp/t.csv", status="COMPLETED"))
    db.commit()
    a = make_product(
        id="a",
        job_id="job",
        name="HORLICKS CLASSIC MALT 500G",
        match_status=MATCH_EXACT_DUPLICATE,
        duplicate_group_id="g1",
        record_status="ACTIVE",
    )
    b = make_product(
        id="b",
        job_id="job",
        source_row_id=2,
        name="HORLICKS CLASSIC MALT 500G",
        match_status=MATCH_EXACT_DUPLICATE,
        duplicate_group_id="g1",
        record_status="ACTIVE",
    )
    unique = make_product(
        id="c",
        job_id="job",
        source_row_id=3,
        name="BOOST 500G",
        barcode="8901030986307",
        price=100.0,
        record_status="ACTIVE",
    )
    db.add_all([a, b, unique])
    db.commit()
    from app.services.clean_query import is_clean_product

    assert is_clean_product(a) is False
    assert is_clean_product(b) is False
    assert is_clean_product(unique) is True


def test_missing_name_price_or_product_id_left_out(db):
    from app.services.clean_query import is_clean_product

    no_name = make_product(id="n", name=None, barcode="8901030986307", price=10.0, record_status="ACTIVE")
    no_price = make_product(id="p", name="BOOST 500G", barcode="8901030986307", price=None, record_status="ACTIVE")
    no_code = make_product(id="c", name="BOOST 500G", barcode=None, original_barcode=None, price=10.0, record_status="ACTIVE")
    ok = make_product(id="ok", name="BOOST 500G", barcode="8901030986307", price=10.0, record_status="ACTIVE")
    assert is_clean_product(no_name) is False
    assert is_clean_product(no_price) is False
    assert is_clean_product(no_code) is False
    assert is_clean_product(ok) is True


def test_barcode_diff_suggestion(db):
    db.add(Job(id="job", original_filename="t.csv", stored_path="/tmp/t.csv", status="COMPLETED"))
    db.commit()
    a = make_product(
        id="a",
        job_id="job",
        name="HORLICKS 500G",
        normalized_name="HORLICKS 500G",
        barcode="111",
        size="500",
        unit="G",
    )
    b = make_product(
        id="b",
        job_id="job",
        source_row_id=2,
        name="HORLICKS 500G",
        normalized_name="HORLICKS 500G",
        barcode="222",
        size="500",
        unit="G",
    )
    db.add_all([a, b])
    db.commit()
    generate_suggestions(db, "job", [a, b])
    db.commit()
    suggestion = db.query(Suggestion).filter(Suggestion.kind == KIND_BARCODE_DIFF).one()
    suggestion.status = SUGGESTION_ACCEPTED
    payload = dict(suggestion.payload or {})
    payload["original_product_id"] = "a"
    suggestion.payload = payload
    db.commit()
    apply_accepted(db, "job")
    db.refresh(a)
    db.refresh(b)
    assert a.record_status == "ACTIVE"
    assert b.record_status in {"DUPLICATE", "MERGED"}


def test_unidentified_keep_and_remove(db):
    db.add(Job(id="job", original_filename="t.csv", stored_path="/tmp/t.csv", status="COMPLETED"))
    db.commit()
    keep = make_product(id="keep", job_id="job", name="BOOST 500G", record_status="SEPARATE", match_status="KEEP_SEPARATE")
    drop = make_product(
        id="drop",
        job_id="job",
        source_row_id=2,
        name="RANDOM ITEM",
        record_status="SEPARATE",
        match_status="KEEP_SEPARATE",
    )
    copy = make_product(
        id="copy",
        job_id="job",
        source_row_id=3,
        name="HORLICKS",
        match_status=MATCH_EXACT_DUPLICATE,
        duplicate_group_id="g1",
        record_status="ACTIVE",
    )
    db.add_all([keep, drop, copy])
    db.commit()
    generate_suggestions(db, "job", [keep, drop, copy])
    db.commit()
    kinds = {s.kind for s in db.query(Suggestion).all()}
    assert KIND_UNIDENTIFIED in kinds
    targets = {s.target_product_id for s in db.query(Suggestion).filter(Suggestion.kind == KIND_UNIDENTIFIED)}
    assert targets == {"keep", "drop"}

    for item in db.query(Suggestion).filter(Suggestion.kind == KIND_UNIDENTIFIED):
        item.status = SUGGESTION_ACCEPTED if item.target_product_id == "keep" else SUGGESTION_REJECTED
    db.commit()
    apply_accepted(db, "job")
    db.refresh(keep)
    db.refresh(drop)
    assert keep.record_status == "ACTIVE"
    assert drop.record_status == "INVALID"
    assert drop.decision == "LEFT_OUT"


def test_undo_suggestion(db):
    from app.services.suggestion_service import undo_suggestions

    db.add(Job(id="job", original_filename="t.csv", stored_path="/tmp/t.csv", status="COMPLETED"))
    db.commit()
    product = make_product(id="p1", job_id="job", name="BOOST 500G", record_status="SEPARATE")
    db.add(product)
    db.commit()
    generate_suggestions(db, "job", [product])
    db.commit()
    suggestion = db.query(Suggestion).filter(Suggestion.kind == KIND_UNIDENTIFIED).one()
    suggestion.status = SUGGESTION_ACCEPTED
    db.commit()
    apply_accepted(db, "job")
    db.refresh(product)
    assert product.record_status == "ACTIVE"
    undo_suggestions(db, [suggestion.id])
    db.refresh(product)
    db.refresh(suggestion)
    assert suggestion.status == "PENDING"
    assert product.record_status == "SEPARATE"


def test_unidentified_reasons_cover_blanks():
    blank = make_product(id="b", source_name="   ", original_barcode="", barcode=None, barcode_status="MISSING")
    reasons = unidentified_reasons(blank)
    assert "Name is only empty spaces" in reasons
    assert "No barcode" in reasons
    spaced = make_product(id="s", source_name=" HORLICKS  500G ", original_barcode=" 8901 ", barcode="8901", barcode_status="SUSPICIOUS")
    spaced_reasons = unidentified_reasons(spaced)
    assert "Name has leading or trailing empty spaces" in spaced_reasons
    assert "Name has extra empty spaces" in spaced_reasons
    assert "Barcode has leading or trailing empty spaces" in spaced_reasons
    assert "No old/new barcode mark (:1 / :2)" not in spaced_reasons


def test_plain_barcode_without_ratio_is_ok():
    product = make_product(
        id="ok",
        name="BOOST 500G",
        source_name="BOOST 500G",
        barcode="8901030986307",
        original_barcode="8901030986307",
        barcode_status="VALID",
        barcode_version=None,
        price=55.0,
        record_status="SEPARATE",
        match_status="KEEP_SEPARATE",
    )
    assert is_plain_ok_product(product) is True
    from app.services.clean_query import is_clean_product

    assert is_clean_product(product) is True
    reasons = unidentified_reasons(product)
    assert "No old/new barcode mark (:1 / :2)" not in reasons
