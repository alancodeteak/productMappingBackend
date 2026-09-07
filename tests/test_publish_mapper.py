from __future__ import annotations

from app.models.product import Product
from app.services.catalog_fields import catalog_fields, parse_combined_size_unit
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


def test_parse_combined_size_unit():
    assert parse_combined_size_unit("60G") == ("60", "G")
    assert parse_combined_size_unit("60 G") == ("60", "G")
    assert parse_combined_size_unit("500ml") == ("500", "ML")
    assert parse_combined_size_unit("1.5 L") == ("1.5", "L")
    assert parse_combined_size_unit("G") == (None, None)


def test_catalog_fields_keeps_split_size_without_name_repeat():
    product = _product(name="Snack Pack", source_name="Snack Pack", size="60", unit="G")
    fields = catalog_fields(product)
    assert fields.size == "60"
    assert fields.unit == "G"


def test_catalog_fields_splits_combined_unit_cell():
    product = _product(name="Snack Pack", source_name="Snack Pack", size="", unit="60G")
    fields = catalog_fields(product)
    assert fields.size == "60"
    assert fields.unit == "G"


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
    assert row["offerPriceMinorPerUnit"] == 4500
    assert row["baseUnit"] == "g"
    assert row["unitSize"] == 180.0
    assert row["status"] == "active"
    assert row["availability"] == "in_stock"


def test_map_product_pack_price_not_multiplied_by_size():
    product = _product(price=65.0, size="500", unit="ML", name="AMUL MILK 500ML", source_name="AMUL MILK 500ML")
    row, error = map_product_to_bulk_row(product)
    assert error is None
    assert row is not None
    assert row["priceMinorPerUnit"] == 6500
    assert row["baseUnit"] == "ml"
    assert row["unitSize"] == 500.0
    assert "500ML" in row["name"].upper()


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


def test_map_product_infers_size_from_name_when_columns_empty():
    product = _product(
        size="",
        unit="",
        name="AMUL MILK 500ML",
        source_name="AMUL MILK 500ML",
        price=65.0,
    )
    row, error = map_product_to_bulk_row(product)
    assert error is None
    assert row is not None
    assert row["baseUnit"] == "ml"
    assert row["unitSize"] == 500.0
    assert row["priceMinorPerUnit"] == 6500


def test_map_product_zero_price_skipped():
    product = _product(price=0)
    row, error = map_product_to_bulk_row(product)
    assert row is None
    assert error == "Price must be greater than 0"


def test_map_product_includes_shop_barcode_when_versioned():
    product = _product(
        barcode="876543",
        original_barcode="876543:1",
        shop_barcode="876543:1",
        barcode_version=1,
    )
    row, error = map_product_to_bulk_row(product)
    assert error is None
    assert row is not None
    assert row["barcode"] == "876543"
    assert row["shopBarcode"] == "876543:1"


def test_map_product_omits_shop_barcode_without_version():
    product = _product(barcode="8901234567890", original_barcode="8901234567890")
    row, error = map_product_to_bulk_row(product)
    assert error is None
    assert row is not None
    assert "shopBarcode" not in row
