from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.utils.values import stringify

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACE_RE = re.compile(r"\s+")


def clean_text(value: Any, *, uppercase: bool = True) -> tuple[str | None, list[str]]:
    original = stringify(value)
    if original is None:
        return None, []

    changes: list[str] = []
    text = unicodedata.normalize("NFKC", original)
    if text != original:
        changes.append("Unicode normalized")

    stripped = text.strip()
    if stripped != text:
        changes.append("Whitespace trimmed")
    text = stripped

    collapsed = _SPACE_RE.sub(" ", text)
    if collapsed != text:
        changes.append("Repeated spaces collapsed")
    text = collapsed

    no_control = _CONTROL_RE.sub("", text)
    if no_control != text:
        changes.append("Control characters removed")
    text = no_control

    if uppercase:
        uppered = text.upper()
        if uppered != text:
            changes.append("Uppercase applied")
        text = uppered

    if text == "":
        changes.append("Empty string converted to null")
        return None, changes
    return text, changes
