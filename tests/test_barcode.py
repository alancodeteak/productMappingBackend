from app.services.barcode_service import clean_barcode, derive_shop_barcode, parse_barcode_version, strip_barcode_version


def test_extracts_barcode_from_extra_text():
    result = clean_barcode("8901030986307 : 1")
    assert result.original == "8901030986307 : 1"
    assert result.clean == "8901030986307"
    assert result.status == "VALID"
    assert result.version == 1
    assert result.has_mixed is False
    assert any("extracted" in change.lower() or "check digit" in change.lower() or "version" in change.lower() for change in result.changes)


def test_version_two_is_newer_than_one():
    old = clean_barcode("8901030986307 : 1")
    new = clean_barcode("8901030986307 : 2")
    assert old.clean == new.clean == "8901030986307"
    assert old.version == 1
    assert new.version == 2
    assert new.version > old.version


def test_parse_barcode_version():
    assert parse_barcode_version("8901030986307:3") == 3
    assert parse_barcode_version("8901030986307") is None


def test_strip_barcode_version():
    assert strip_barcode_version("8901030986307 : 2") == "8901030986307"
    assert strip_barcode_version("8901030986307:1") == "8901030986307"
    assert strip_barcode_version("8901030986307") == "8901030986307"


def test_derive_shop_barcode():
    assert derive_shop_barcode("876543:1", 1) == "876543:1"
    assert derive_shop_barcode("8901030986307 : 1", 1) == "8901030986307 : 1"
    assert derive_shop_barcode("8901030986307", None) is None
    assert derive_shop_barcode(None, 1) is None


def test_versioned_barcode_sets_shop_barcode_on_clean():
    result = clean_barcode("876543:1")
    shop_barcode = derive_shop_barcode(result.original, result.version)
    assert result.clean == "876543"
    assert result.version == 1
    assert shop_barcode == "876543:1"


def test_missing_barcode():
    result = clean_barcode(None)
    assert result.clean is None
    assert result.original is None
    assert result.status == "MISSING"


def test_invalid_check_digit_is_not_rewritten():
    result = clean_barcode("8901030986308")
    assert result.clean == "8901030986308"
    assert result.original == "8901030986308"
    assert result.status == "INVALID"
    assert "GTIN check digit invalid" in result.changes


def test_suspicious_short_barcode():
    result = clean_barcode("12345")
    assert result.clean == "12345"
    assert result.status == "SUSPICIOUS"


def test_float_like_excel_barcode():
    result = clean_barcode(8901030986307.0)
    assert result.clean == "8901030986307"
    assert result.status == "VALID"


def test_mixed_characters_flag():
    result = clean_barcode("ABC8901030986307")
    assert result.has_mixed is True
