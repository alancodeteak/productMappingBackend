from __future__ import annotations

import re
from typing import Any

from app.services.cleaning_service import clean_text

_NUM_UNIT_RE = re.compile(r"(?P<num>\d+(?:\.\d+)?)(?P<unit>[A-Z]+)")


def _sorted_unit_keys(unit_map: dict[str, str]) -> list[str]:
    return sorted(unit_map.keys(), key=len, reverse=True)


def normalize_name(value: Any, unit_map: dict[str, str]) -> tuple[str | None, list[str]]:
    text, changes = clean_text(value, uppercase=True)
    if text is None:
        return None, changes

    spaced = _NUM_UNIT_RE.sub(lambda m: f"{m.group('num')} {m.group('unit')}", text)
    if spaced != text:
        changes.append("Inserted space between number and unit")
        text = spaced

    tokens = text.split(" ")
    mapped_tokens: list[str] = []
    for token in tokens:
        replacement = unit_map.get(token)
        if replacement and replacement != token:
            changes.append(f"{token} → {replacement}")
            mapped_tokens.append(replacement)
        else:
            mapped_tokens.append(token)
    text = " ".join(mapped_tokens)

    compact = re.sub(
        r"(\d+(?:\.\d+)?)\s+(G|KG|ML|L|MG|PC)\b",
        lambda m: f"{m.group(1)}{m.group(2)}",
        text,
    )
    if compact != text:
        changes.append("Size and unit compacted")
        text = compact

    text = re.sub(r"\s+", " ", text).strip()
    return text or None, changes


def normalize_brand(value: Any) -> tuple[str | None, list[str]]:
    return clean_text(value, uppercase=True)
