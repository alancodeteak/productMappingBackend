from app.matching.rules import DEFAULT_UNIT_MAP
from app.models.product import Product
from app.services.attribute_service import extract_attributes
from app.services.catalog_fields import catalog_fields
from app.services.normalization_service import normalize_name


def test_unit_synonyms_normalize_to_compact_form():
    samples = [
        "HORLICKS CLASSIC MALT 500 GM",
        "HORLICKS CLASSIC MALT 500GM",
        "HORLICKS CLASSIC MALT 500 GRAM",
        "HORLICKS CLASSIC MALT 500 GRAMS",
    ]
    normalized = [normalize_name(sample, DEFAULT_UNIT_MAP)[0] for sample in samples]
    assert set(normalized) == {"HORLICKS CLASSIC MALT 500G"}


def test_packaging_is_preserved():
    value, _ = normalize_name("HORLICKS CLASSIC MALT 500GM JAR", DEFAULT_UNIT_MAP)
    assert value == "HORLICKS CLASSIC MALT 500G JAR"


def test_attribute_extraction_example():
    name, _ = normalize_name("HORLICKS CLASSIC MALT CHOCOLATE 500GM JAR", DEFAULT_UNIT_MAP)
    attrs = extract_attributes(
        name,
        explicit_brand=None,
        explicit_unit=None,
        packaging_terms=["JAR", "BOTTLE"],
        flavor_terms=["CHOCOLATE", "VANILLA"],
        brand_is_first_token=True,
    )
    assert attrs.brand == "HORLICKS"
    assert attrs.size == "500"
    assert attrs.unit == "G"
    assert attrs.packaging == "JAR"
    assert attrs.flavor == "CHOCOLATE"


def test_catalog_fields_split_brand_product_size_and_unit():
    product = Product(
        id="p1",
        job_id="job",
        source_row_id=1,
        name="ADUKALE CHAKLI PLAIN 180G",
        normalized_name="ADUKALE CHAKLI PLAIN 180G",
        brand="ADUKALE",
        normalized_brand="ADUKALE",
        size="180",
        unit="G",
    )
    fields = catalog_fields(product)
    assert fields.brand == "ADUKALE"
    assert fields.product_name == "CHAKLI PLAIN"
    assert fields.size == "180"
    assert fields.unit == "G"


def test_catalog_fields_clear_unit_copied_from_product_name():
    product = Product(
        id="p1",
        job_id="job",
        source_row_id=1,
        name="ADUKALE CORN FLAKES MIXTURE",
        normalized_name="ADUKALE CORN FLAKES MIXTURE",
        brand="ADUKALE",
        normalized_brand="ADUKALE",
        unit="ADUKALE CORN FLAKES MIXTURE",
    )
    fields = catalog_fields(product)
    assert fields.product_name == "CORN FLAKES MIXTURE"
    assert fields.size is None
    assert fields.unit is None
