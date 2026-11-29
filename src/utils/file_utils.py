from datetime import datetime, timedelta, timezone
from threading import Lock

_DOWNLOADS = {}
_LOCK = Lock()
_TTL = timedelta(hours=1)

def save_download(file_id, content, filename):
    now = datetime.now(timezone.utc)
    with _LOCK:
        _purge(now)
        _DOWNLOADS[file_id] = (bytes(content), filename, now + _TTL)

def get_download(file_id):
    now = datetime.now(timezone.utc)
    with _LOCK:
        _purge(now)
        item = _DOWNLOADS.get(file_id)
        if item is None:
            return None
        content, filename, _expires = item
        return content, filename

def _purge(now):
    expired = [key for key, value in _DOWNLOADS.items() if value[2] <= now]
    for key in expired:
        _DOWNLOADS.pop(key, None)
