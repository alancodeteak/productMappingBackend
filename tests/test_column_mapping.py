from app.services.excel_service import detect_mapping


def test_alias_detection():
    mapping = detect_mapping(["Item Name", "EAN Code", "Selling Price", "Manufacturer", "Department", "UOM"])
    assert mapping["name"] == "Item Name"
    assert mapping["barcode"] == "EAN Code"
    assert mapping["price"] == "Selling Price"
    assert mapping["brand"] == "Manufacturer"
    assert mapping["category"] == "Department"
    assert mapping["unit"] == "UOM"


def test_unmapped_fields_are_none():
    mapping = detect_mapping(["Foo", "Bar"])
    assert mapping["name"] is None
    assert mapping["barcode"] is None
