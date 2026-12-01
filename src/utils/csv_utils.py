"""CSV parsing and formula-safe annotated export helpers."""

from __future__ import annotations

import csv
from io import StringIO
from typing import Any, Iterable

import pandas as pd

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection when exporting untrusted SMS text."""
    if value is None:
        return ""
    text = str(value)
    if text.lstrip().startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def parse_csv(uploaded_file: Any) -> pd.DataFrame:
    """Decode an uploaded CSV file (UTF-8 / UTF-8-SIG) into a DataFrame."""
    raw = uploaded_file.read()
    text = raw.decode("utf-8-sig")
    return pd.read_csv(StringIO(text))


def build_annotated_csv(results: Iterable[dict[str, Any]]) -> bytes:
    """Build a UTF-8-SIG CSV export containing all processed and invalid rows."""
    output = StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=[
            "original_message",
            "cleaned_message",
            "predicted_label",
            "prediction",
            "confidence_score",
            "spam_probability",
            "status_note",
        ],
    )
    writer.writeheader()
    for row in results:
        probabilities = row.get("probabilities") or {}
        writer.writerow(
            {
                "original_message": sanitize_csv_cell(row.get("original_text", "")),
                "cleaned_message": sanitize_csv_cell(row.get("cleaned_text", "")),
                "predicted_label": sanitize_csv_cell(row.get("label", "")),
                "prediction": sanitize_csv_cell(row.get("prediction", "")),
                "confidence_score": row.get("confidence") if row.get("confidence") is not None else "",
                "spam_probability": probabilities.get("spam") if probabilities.get("spam") is not None else "",
                "status_note": sanitize_csv_cell(row.get("error", "ok")),
            }
        )
    return output.getvalue().encode("utf-8-sig")
