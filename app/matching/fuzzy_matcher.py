from __future__ import annotations

from rapidfuzz import fuzz


def name_similarity(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    scores = [
        fuzz.ratio(a, b),
        fuzz.WRatio(a, b),
        fuzz.token_sort_ratio(a, b),
        fuzz.token_set_ratio(a, b),
    ]
    return max(scores) / 100.0
