from __future__ import annotations

import re
from dataclasses import dataclass

SIZE_RE = re.compile(r"(?P<size>\d+(?:\.\d+)?)(?P<unit>G|KG|ML|L|MG|PC)\b")


@dataclass
class ExtractedAttributes:
    brand: str | None = None
    size: str | None = None
    unit: str | None = None
    packaging: str | None = None
    flavor: str | None = None
    variant: str | None = None


def extract_attributes(
    normalized_name: str | None,
    *,
    explicit_brand: str | None,
    explicit_unit: str | None,
    packaging_terms: list[str],
    flavor_terms: list[str],
    brand_is_first_token: bool,
) -> ExtractedAttributes:
    attrs = ExtractedAttributes(brand=explicit_brand, unit=explicit_unit)
    if not normalized_name:
        return attrs

    tokens = normalized_name.split(" ")
    remaining = list(tokens)

    if attrs.brand is None and brand_is_first_token and tokens:
        first = tokens[0]
        if first.isalpha() and len(first) > 1:
            attrs.brand = first

    packaging_set = {term.upper() for term in packaging_terms}
    for term in sorted(packaging_set, key=len, reverse=True):
        if term in remaining:
            attrs.packaging = term
            remaining = [t for t in remaining if t != term]
            break

    flavor_set = sorted((term.upper() for term in flavor_terms), key=len, reverse=True)
    name_for_flavor = " ".join(remaining)
    for flavor in flavor_set:
        flavor_tokens = flavor.split(" ")
        if _contains_sequence(remaining, flavor_tokens) or flavor in name_for_flavor:
            attrs.flavor = flavor
            remaining = _remove_sequence(remaining, flavor_tokens)
            break

    match = SIZE_RE.search(normalized_name)
    if match:
        attrs.size = match.group("size")
        attrs.unit = match.group("unit")
        remaining = [t for t in remaining if t != f"{attrs.size}{attrs.unit}" and t != attrs.unit]

    if attrs.brand and remaining and remaining[0] == attrs.brand:
        remaining = remaining[1:]

    variant_tokens = [t for t in remaining if not SIZE_RE.fullmatch(t)]
    attrs.variant = " ".join(variant_tokens) or None
    return attrs


def _contains_sequence(tokens: list[str], seq: list[str]) -> bool:
    n, m = len(tokens), len(seq)
    if m == 0 or m > n:
        return False
    for i in range(n - m + 1):
        if tokens[i : i + m] == seq:
            return True
    return False


def _remove_sequence(tokens: list[str], seq: list[str]) -> list[str]:
    n, m = len(tokens), len(seq)
    for i in range(n - m + 1):
        if tokens[i : i + m] == seq:
            return tokens[:i] + tokens[i + m :]
    return tokens
