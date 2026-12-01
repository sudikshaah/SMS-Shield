"""Bounded in-memory store for generated bulk CSV download artifacts."""

from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from threading import Lock

_DOWNLOADS: OrderedDict[str, tuple[bytes, str, datetime]] = OrderedDict()
_LOCK = Lock()
_TTL = timedelta(hours=1)
_MAX_ENTRIES = 25
_MAX_TOTAL_BYTES = 25 * 1024 * 1024  # 25 MB cap to protect small PaaS RAM limits


def save_download(file_id: str, content: bytes, filename: str) -> None:
    """Store downloadable CSV bytes with TTL and bounded memory eviction."""
    now = datetime.now(timezone.utc)
    payload = bytes(content)
    with _LOCK:
        _purge(now)
        if file_id in _DOWNLOADS:
            _DOWNLOADS.pop(file_id, None)
        _DOWNLOADS[file_id] = (payload, filename, now + _TTL)
        _evict_if_needed()


def get_download(file_id: str) -> tuple[bytes, str] | None:
    """Retrieve stored CSV bytes by ID if present and unexpired."""
    now = datetime.now(timezone.utc)
    with _LOCK:
        _purge(now)
        item = _DOWNLOADS.get(file_id)
        if item is None:
            return None
        _DOWNLOADS.move_to_end(file_id)
        content, filename, _expires = item
        return content, filename


def _purge(now: datetime) -> None:
    expired = [key for key, value in _DOWNLOADS.items() if value[2] <= now]
    for key in expired:
        _DOWNLOADS.pop(key, None)


def _evict_if_needed() -> None:
    while len(_DOWNLOADS) > _MAX_ENTRIES or _total_bytes() > _MAX_TOTAL_BYTES:
        if len(_DOWNLOADS) <= 1:
            break
        _DOWNLOADS.popitem(last=False)


def _total_bytes() -> int:
    return sum(len(item[0]) for item in _DOWNLOADS.values())
