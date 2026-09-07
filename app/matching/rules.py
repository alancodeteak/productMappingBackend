from __future__ import annotations

from copy import deepcopy
from typing import Any

CANONICAL_FIELDS = (
    "name",
    "barcode",
    "price",
    "brand",
    "category",
    "size",
    "unit",
)

COLUMN_ALIASES: dict[str, list[str]] = {
    "name": [
        "product name",
        "name",
        "product",
        "item name",
        "item",
        "description",
        "product description",
    ],
    "barcode": [
        "barcode",
        "ean",
        "ean code",
        "ean13",
        "ean-13",
        "upc",
        "gtin",
        "gtin code",
    ],
    "price": [
        "price",
        "mrp",
        "sale price",
        "selling price",
        "saleprice",
        "sales price",
        "unit price",
    ],
    "brand": [
        "brand",
        "manufacturer",
        "company",
        "make",
    ],
    "category": [
        "category",
        "product category",
        "department",
        "group",
    ],
    "size": [
        "size",
        "qty",
        "quantity",
        "pack size",
        "packsize",
        "net weight",
        "netweight",
        "weight",
        "unit size",
        "unitsize",
    ],
    "unit": [
        "unit",
        "uom",
        "measurement",
        "uom name",
    ],
}

DEFAULT_UNIT_MAP: dict[str, str] = {
    "GM": "G",
    "GMS": "G",
    "GRAM": "G",
    "GRAMS": "G",
    "GR": "G",
    "G": "G",
    "KGM": "KG",
    "KGS": "KG",
    "KILO": "KG",
    "KILOS": "KG",
    "KILOGRAM": "KG",
    "KILOGRAMS": "KG",
    "KG": "KG",
    "LTR": "L",
    "LT": "L",
    "LITRE": "L",
    "LITRES": "L",
    "LITER": "L",
    "LITERS": "L",
    "L": "L",
    "ML": "ML",
    "MLS": "ML",
    "MILLILITRE": "ML",
    "MILLILITER": "ML",
    "MG": "MG",
    "PC": "PC",
    "PCS": "PC",
    "PIECE": "PC",
    "PIECES": "PC",
}

DEFAULT_PACKAGING = [
    "JAR",
    "BOTTLE",
    "POUCH",
    "BOX",
    "TIN",
    "CAN",
    "SACHET",
    "PACK",
    "PACKET",
    "BAG",
    "TUBE",
    "CARTON",
    "REFILL",
    "PET",
]

DEFAULT_FLAVORS = [
    "CHOCOLATE",
    "VANILLA",
    "STRAWBERRY",
    "MANGO",
    "BANANA",
    "COFFEE",
    "CARAMEL",
    "HONEY",
    "BADAM",
    "KESAR",
    "ELAICHI",
    "ROSE",
    "BUTTERSCOTCH",
    "COOKIES AND CREAM",
    "DARK CHOCOLATE",
]

DEFAULT_SETTINGS: dict[str, Any] = {
    "auto_merge_threshold": 95,
    "review_threshold": 80,
    "weights": {
        "name": 40,
        "brand": 15,
        "size": 15,
        "variant": 10,
        "packaging": 10,
        "barcode": 10,
    },
    "unit_map": DEFAULT_UNIT_MAP,
    "packaging_terms": DEFAULT_PACKAGING,
    "flavor_terms": DEFAULT_FLAVORS,
    "brand_is_first_token": True,
    "max_block_size": 150,
    "name_prefix_length": 8,
}

RECORD_STATUS_ACTIVE = "ACTIVE"
RECORD_STATUS_DUPLICATE = "DUPLICATE"
RECORD_STATUS_REVIEW = "REVIEW"
RECORD_STATUS_INVALID = "INVALID"
RECORD_STATUS_SEPARATE = "SEPARATE"
RECORD_STATUS_MERGED = "MERGED"

MATCH_EXACT_DUPLICATE = "EXACT_DUPLICATE"
MATCH_SAME_BARCODE_DIFFERENT_NAME = "SAME_BARCODE_DIFFERENT_NAME"
MATCH_POSSIBLE_DUPLICATE = "POSSIBLE_DUPLICATE"
MATCH_KEEP_SEPARATE = "KEEP_SEPARATE"
MATCH_AUTO_SAME = "AUTO_SAME"

DECISION_AUTO_SAME = "AUTO_SAME"
DECISION_REVIEW = "MANUAL_REVIEW"
DECISION_KEEP_SEPARATE = "KEEP_SEPARATE"
DECISION_SAME_PRODUCT = "SAME_PRODUCT"

REVIEW_PENDING = "PENDING"
REVIEW_SAME_AWAITING_ORIGINAL = "SAME_AWAITING_ORIGINAL"
REVIEW_APPROVED_SAME = "APPROVED_SAME"
REVIEW_REJECTED_DIFFERENT = "REJECTED_DIFFERENT"
REVIEW_SKIPPED = "SKIPPED"

RECOMMENDATION_SAME = "SAME_PRODUCT"
RECOMMENDATION_REVIEW = "MANUAL_REVIEW"
RECOMMENDATION_SEPARATE = "KEEP_SEPARATE"

JOB_UPLOAD = "UPLOAD"
JOB_QUEUED = "QUEUED"
JOB_PROCESSING = "PROCESSING"
JOB_MATCHING = "MATCHING"
JOB_REVIEW_READY = "REVIEW_READY"
JOB_COMPLETED = "COMPLETED"
JOB_FAILED = "FAILED"

BARCODE_VALID = "VALID"
BARCODE_INVALID = "INVALID"
BARCODE_MISSING = "MISSING"
BARCODE_SUSPICIOUS = "SUSPICIOUS"


def merge_settings(overrides: dict[str, Any] | None) -> dict[str, Any]:
    merged = deepcopy(DEFAULT_SETTINGS)
    if not overrides:
        return merged
    for key, value in overrides.items():
        if key == "weights" and isinstance(value, dict):
            merged["weights"].update(value)
        elif key == "unit_map" and isinstance(value, dict):
            merged["unit_map"].update({str(k).upper(): str(v).upper() for k, v in value.items()})
        elif key in {"packaging_terms", "flavor_terms"} and isinstance(value, list):
            merged[key] = [str(item).upper() for item in value]
        else:
            merged[key] = value
    return merged
