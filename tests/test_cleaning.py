from app.services.cleaning_service import clean_text


def test_trim_and_collapse_spaces():
    value, changes = clean_text("  Horlicks   500 GM ")
    assert value == "HORLICKS 500 GM"
    assert "Whitespace trimmed" in changes
    assert "Repeated spaces collapsed" in changes
    assert "Uppercase applied" in changes


def test_empty_string_becomes_null():
    value, changes = clean_text("   ")
    assert value is None
    assert "Empty string converted to null" in changes


def test_none_passthrough():
    value, changes = clean_text(None)
    assert value is None
    assert changes == []
