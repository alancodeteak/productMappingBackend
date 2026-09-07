from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.matching.rules import (
    BARCODE_INVALID,
    BARCODE_MISSING,
    BARCODE_SUSPICIOUS,
    BARCODE_VALID,
)
from app.utils.values import stringify

_DIGIT_RE = re.compile(r"\d+")
_VERSION_RE = re.compile(r"^(?P<body>.*?)\s*:\s*(?P<ver>\d+)\s*$")
_LETTER_RE = re.compile(r"[A-Za-z]")


@dataclass
class BarcodeResult:
    clean: str | None
    original: str | None
    status: str
    changes: list[str] = field(default_factory=list)
    version: int | None = None
    has_mixed: bool = False


def _gtin_check_digit_valid(digits: str) -> bool:
    if len(digits) not in {8, 12, 13, 14}:
        return False
    body, check = digits[:-1], int(digits[-1])
    total = 0
    for i, ch in enumerate(reversed(body)):
        n = int(ch)
        total += n * (3 if i % 2 == 0 else 1)
    expected = (10 - (total % 10)) % 10
    return expected == check


def parse_barcode_version(original: str | None) -> int | None:
    if not original:
        return None
    match = _VERSION_RE.match(original.strip())
    if not match:
        return None
    return int(match.group("ver"))


def derive_shop_barcode(original: str | None, version: int | None) -> str | None:
    """Return the exact versioned shop code when Excel had a :n suffix."""
    if version is None or not original:
        return None
    return original.strip()


def strip_barcode_version(value: str | None) -> str | None:
    """Return the barcode number only, without a trailing :n shop version."""
    if not value:
        return None
    text = value.strip()
    match = _VERSION_RE.match(text)
    if match:
        text = match.group("body").strip()
    digits = "".join(_DIGIT_RE.findall(text))
    return digits or text or None


def clean_barcode(value: Any) -> BarcodeResult:
    """Return cleaned barcode metadata. Never invents a valid code."""
    original = stringify(value)
    if original is None:
        return BarcodeResult(None, None, BARCODE_MISSING)

    changes: list[str] = []
    version = parse_barcode_version(original)
    has_mixed = bool(_LETTER_RE.search(original))
    groups = _DIGIT_RE.findall(original)
    if not groups:
        return BarcodeResult(None, original, BARCODE_INVALID, ["No numeric barcode found"], version, has_mixed)

    candidate = max(groups, key=len)
    if candidate != original:
        changes.append("Numeric barcode extracted")
    if version is not None:
        changes.append(f"Shop barcode version :{version}")
    if has_mixed:
        changes.append("Non-numeric text stripped from barcode")

    if len(candidate) < 8:
        return BarcodeResult(candidate, original, BARCODE_SUSPICIOUS, changes + ["Barcode shorter than 8 digits"], version, has_mixed)
    if len(candidate) > 14:
        return BarcodeResult(candidate, original, BARCODE_SUSPICIOUS, changes + ["Barcode longer than 14 digits"], version, has_mixed)
    if len(candidate) not in {8, 12, 13, 14}:
        return BarcodeResult(
            candidate,
            original,
            BARCODE_SUSPICIOUS,
            changes + [f"Unusual barcode length {len(candidate)}"],
            version,
            has_mixed,
        )

    if _gtin_check_digit_valid(candidate):
        changes.append("GTIN check digit valid")
        return BarcodeResult(candidate, original, BARCODE_VALID, changes, version, has_mixed)

    changes.append("GTIN check digit invalid")
    return BarcodeResult(candidate, original, BARCODE_INVALID, changes, version, has_mixed)
