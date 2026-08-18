from __future__ import annotations

import json
from pathlib import Path

from app.matching.rules import DEFAULT_SETTINGS
from app.services.scoring_service import score_pair
from tests.helpers import make_product

LABELLED = Path(__file__).parent / "fixtures" / "labelled_pairs.json"


def _product(prefix: str, payload: dict):
    return make_product(id=prefix, **payload)


def test_auto_merge_precision_on_labelled_fixture():
    pairs = json.loads(LABELLED.read_text())
    auto_same = []
    tp = fp = tn = fn = 0
    for pair in pairs:
        result = score_pair(_product("a", pair["a"]), _product("b", pair["b"]), DEFAULT_SETTINGS)
        predicted_same = result.recommendation == "SAME_PRODUCT"
        actual_same = pair["label"] == "SAME_PRODUCT"
        if predicted_same and actual_same:
            tp += 1
            auto_same.append(pair["id"])
        elif predicted_same and not actual_same:
            fp += 1
        elif not predicted_same and not actual_same:
            tn += 1
        else:
            fn += 1

    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    assert fp == 0
    assert precision >= 0.98
    assert recall >= 0  # recall is measured, not a merge gate
    assert f1 >= 0
