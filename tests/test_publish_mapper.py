from __future__ import annotations

from app.models.product import Product
from app.services.publish_mapper import map_product_to_bulk_row, slugify


def _product(**kwargs) -> Product:
    defaults = {
        "job_id": "job-1",
        "source_row_id": 0,
        "name": "ADUKALE CHAKLI PLAIN 180G",
        "source_name": "ADUKALE CHAKLI PLAIN 180G",
        "barcode": "8901234567890",
        "original_barcode": "8901234567890",
        "barcode_status": "VALID",
        "price": 45.0,
        "size": "180",
        "unit": "G",
        "brand": "ADUKALE",
        "normalized_brand": "ADUKALE",
        "record_status": "ACTIVE",
    }
    defaults.update(kwargs)
    return Product(**defaults)


def test_slugify_kebab_case():
    assert slugify("Tata Salt 1kg") == "tata-salt-1kg"


def test_map_product_price_in_paise_and_units():
    product = _product()
    row, error = map_product_to_bulk_row(product)
    assert error is None
    assert row is not None
    assert row["name"] == "ADUKALE CHAKLI PLAIN 180G"
    assert row["slug"] == "adukale-chakli-plain-180g"
    assert row["upc"] == "8901234567890"
    assert row["barcode"] == "8901234567890"
    assert row["priceMinorPerUnit"] == 4500
    assert row["baseUnit"] == "g"
    assert row["unitSize"] == 180.0
    assert row["status"] == "active"
    assert row["availability"] == "in_stock"


def test_map_product_missing_price_skipped():
    product = _product(price=None)
    row, error = map_product_to_bulk_row(product)
    assert row is None
    assert error == "Not a clean product"


def test_map_product_default_unit_when_missing():
    product = _product(size="", unit="", name="Plain Rice", source_name="Plain Rice")
    row, error = map_product_to_bulk_row(product)
    assert error is None
    assert row is not None
    assert row["baseUnit"] == "each"
    assert row["unitSize"] == 1.0
