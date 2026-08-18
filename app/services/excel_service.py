from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from app.config import PREVIEW_ROWS
from app.matching.rules import CANONICAL_FIELDS, COLUMN_ALIASES
from app.utils.values import json_safe, stringify


def read_tabular(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    raise ValueError(f"Unsupported file type: {suffix}")


def detect_mapping(columns: list[str]) -> dict[str, str | None]:
    mapping: dict[str, str | None] = {field: None for field in CANONICAL_FIELDS}
    used: set[str] = set()
    normalized = {col: str(col).strip().lower() for col in columns}

    for field, aliases in COLUMN_ALIASES.items():
        for col, lowered in normalized.items():
            if col in used:
                continue
            if lowered in aliases:
                mapping[field] = col
                used.add(col)
                break
    return mapping


def preview_frame(df: pd.DataFrame, limit: int = PREVIEW_ROWS) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for _, row in df.head(limit).iterrows():
        rows.append({str(k): json_safe(v) for k, v in row.items()})
    return rows


def mapped_value(row: pd.Series, mapping: dict[str, str | None], field: str) -> Any:
    source = mapping.get(field)
    if not source or source not in row.index:
        return None
    return row[source]


def original_row_dict(row: pd.Series) -> dict[str, Any]:
    return {str(k): json_safe(v) for k, v in row.items()}


def coerce_price(value: Any) -> float | None:
    text = stringify(value)
    if text is None:
        return None
    cleaned = text.replace(",", "").replace("₹", "").replace("$", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None
