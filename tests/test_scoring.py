from app.matching.rules import DEFAULT_SETTINGS
from app.services.scoring_service import score_pair
from tests.helpers import make_product


def test_high_confidence_same_barcode_and_name():
    a = make_product(
        id="a",
        normalized_name="HORLICKS CLASSIC MALT 500G",
        normalized_brand="HORLICKS",
        size="500",
        unit="G",
        packaging="JAR",
        variant="CLASSIC MALT",
        barcode="8901030986307",
        barcode_status="VALID",
    )
    b = make_product(
        id="b",
        normalized_name="HORLICKS CLASSIC MALT 500G",
        normalized_brand="HORLICKS",
        size="500",
        unit="G",
        packaging="JAR",
        variant="CLASSIC MALT",
        barcode="8901030986307",
        barcode_status="VALID",
    )
    result = score_pair(a, b, DEFAULT_SETTINGS)
    assert result.overall_score >= 95
    assert result.recommendation == "SAME_PRODUCT"
    assert any(reason["ok"] for reason in result.reasons)


def test_obviously_different_products_score_low():
    a = make_product(
        id="a",
        normalized_name="HORLICKS CLASSIC MALT 500G",
        normalized_brand="HORLICKS",
        size="500",
        unit="G",
        barcode="8901030986307",
    )
    b = make_product(
        id="b",
        normalized_name="AMUL TAZA 500ML",
        normalized_brand="AMUL",
        size="500",
        unit="ML",
        barcode="8901262090023",
    )
    result = score_pair(a, b, DEFAULT_SETTINGS)
    assert result.overall_score < 80
    assert result.recommendation == "KEEP_SEPARATE"


def test_explanations_are_present():
    a = make_product(id="a", normalized_name="HORLICKS 500G", normalized_brand="HORLICKS", size="500", unit="G", barcode="1")
    b = make_product(id="b", normalized_name="HORLICKS 500G", normalized_brand="HORLICKS", size="500", unit="G", barcode="2")
    result = score_pair(a, b, DEFAULT_SETTINGS)
    labels = [item["label"] for item in result.reasons]
    assert any("barcode" in label.lower() for label in labels)
    assert any("name" in label.lower() for label in labels)
