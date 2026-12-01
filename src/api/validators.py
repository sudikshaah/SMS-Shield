"""Input and CSV validation helpers for the SMS Shield Flask API."""

from __future__ import annotations

from typing import Any, Iterable

MAX_TEXT_LENGTH = 1000
ALLOWED_TEXT_COLUMNS = ("message", "text", "sms", "original_text", "v2")


def extract_single_message(payload: dict[str, Any]) -> Any:
    """Read canonical ``message`` field or backward-compatible ``text`` field."""
    if "message" in payload:
        return payload.get("message")
    return payload.get("text")


def validate_text(value: Any) -> tuple[bool, str | None]:
    """Validate an individual SMS text input."""
    if not isinstance(value, str):
        return False, "The 'message' (or 'text') field must be a string."
    if not value.strip():
        return False, "The message text cannot be empty."
    if len(value) > MAX_TEXT_LENGTH:
        return False, f"Text must not exceed {MAX_TEXT_LENGTH} characters."
    return True, None


def find_text_column(
    columns: Iterable[Any],
    requested_column: str | None = None,
) -> Any:
    """Locate the SMS text column in an uploaded CSV DataFrame.

    If ``requested_column`` is provided, matches it case-insensitively and returns
    ``None`` when absent so unexpected columns are not silently substituted.
    Otherwise falls back to ``ALLOWED_TEXT_COLUMNS``.
    """
    normalized = {str(column).strip().lower(): column for column in columns}

    if isinstance(requested_column, str) and requested_column.strip():
        return normalized.get(requested_column.strip().lower())

    for candidate in ALLOWED_TEXT_COLUMNS:
        if candidate in normalized:
            return normalized[candidate]
    return None
