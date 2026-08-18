from app.matching.rules import DEFAULT_SETTINGS, MATCH_EXACT_DUPLICATE
from app.services.matching_service import detect_exact_duplicates, detect_same_barcode_different_name
from app.services.scoring_service import score_pair
from tests.helpers import make_product


def test_exact_duplicate_groups_without_deleting():
    a = make_product(id="a", normalized_name="HORLICKS CLASSIC MALT 500G", barcode="8901030986307")
    b = make_product(id="b", source_row_id=2, normalized_name="HORLICKS CLASSIC MALT 500G", barcode="8901030986307")
    detect_exact_duplicates([a, b])
    assert a.match_status == MATCH_EXACT_DUPLICATE
    assert b.match_status == MATCH_EXACT_DUPLICATE
    assert a.duplicate_group_id == b.duplicate_group_id
    assert a.record_status == "ACTIVE"
    assert b.record_status == "ACTIVE"


def test_same_barcode_different_name():
    a = make_product(id="a", normalized_name="HORLICKS CLASSIC 500G", barcode="8901234567890")
    b = make_product(id="b", normalized_name="HORLICKS CLASSIC MALT 500G", barcode="8901234567890")
    pairs = detect_same_barcode_different_name([a, b])
    assert len(pairs) == 1


def test_different_size_and_barcode_keep_separate():
    a = make_product(
        id="a",
        normalized_name="HORLICKS CLASSIC MALT 500G",
        normalized_brand="HORLICKS",
        size="500",
        unit="G",
        barcode="111",
    )
    b = make_product(
        id="b",
        normalized_name="HORLICKS CLASSIC MALT 1KG",
        normalized_brand="HORLICKS",
        size="1",
        unit="KG",
        barcode="222",
    )
    result = score_pair(a, b, DEFAULT_SETTINGS)
    assert result.recommendation == "KEEP_SEPARATE"
    assert result.overall_score < 80


def test_same_name_different_barcode_is_not_auto_merged():
    a = make_product(
        id="a",
        normalized_name="NESTLE EVERYDAY 400G POUCH",
        normalized_brand="NESTLE",
        size="400",
        unit="G",
        packaging="POUCH",
        barcode="111",
        variant="EVERYDAY",
    )
    b = make_product(
        id="b",
        normalized_name="NESTLE EVERYDAY 400G POUCH",
        normalized_brand="NESTLE",
        size="400",
        unit="G",
        packaging="POUCH",
        barcode="222",
        variant="EVERYDAY",
    )
    result = score_pair(a, b, DEFAULT_SETTINGS)
    assert result.recommendation != "SAME_PRODUCT" or result.overall_score < DEFAULT_SETTINGS["auto_merge_threshold"]
    assert result.recommendation in {"MANUAL_REVIEW", "KEEP_SEPARATE", "SAME_PRODUCT"}
    assert result.overall_score < DEFAULT_SETTINGS["auto_merge_threshold"]
