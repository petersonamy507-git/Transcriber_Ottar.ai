"""
When was each file queued, started and finished?

Kept in timings.json next to the code, so the times survive a page reload and a
backend restart. Times are Unix seconds. A file that was processed before this
was added has no record: the API then shows no times for it.

  queued    the upload finished (or a failed file was retried)
  started   the processor began this file (log line "Processing: <file>")
  finished  the processor wrote the result (log line "Output saved to:" or a failure)
"""
import json
import os
import threading
import time

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timings.json")

_lock = threading.Lock()
_data: dict[str, dict] = {}


def _load() -> None:
    try:
        with open(PATH, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            _data.update({k: v for k, v in loaded.items() if isinstance(v, dict)})
    except (OSError, ValueError):
        pass  # no file yet, or unreadable: start empty


def _save() -> None:
    """Write the file in one step, so a crash never leaves half of it. Call while holding _lock."""
    try:
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_data, f)
        os.replace(tmp, PATH)
    except OSError:
        pass  # times are a convenience: never fail a request because of them


def mark_queued(name: str) -> None:
    """A file joined the queue (a new upload, or a retry): start its record again."""
    with _lock:
        _data[name] = {"queued": time.time()}
        _save()


def mark_started(name: str) -> None:
    with _lock:
        rec = _data.setdefault(name, {"queued": time.time()})
        rec["started"] = time.time()
        rec.pop("finished", None)
        _save()


def mark_finished(name: str) -> None:
    with _lock:
        rec = _data.setdefault(name, {})
        rec["finished"] = time.time()
        _save()


def forget(name: str) -> None:
    with _lock:
        if _data.pop(name, None) is not None:
            _save()


def get(name: str) -> dict:
    """A copy of the record: keys queued, started, finished (any may be missing)."""
    with _lock:
        return dict(_data.get(name, {}))


_load()
