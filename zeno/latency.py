"""Stage-latency telemetry for spoken replies (in-memory ring buffer).

Samples are recorded per turn: how long the brain took, when the first
audio started, and the total. The System Console shows p50s from these
so speed work is measured instead of guessed.
"""
from __future__ import annotations

import statistics
import threading
import time
from collections import deque
from datetime import datetime, timezone

_LOCK = threading.Lock()
_SAMPLES: deque[dict] = deque(maxlen=50)


def record(sample: dict) -> None:
    entry = {"at": datetime.now(timezone.utc).timestamp()}
    for key in ("brain_ms", "first_audio_ms", "total_ms"):
        value = sample.get(key)
        if isinstance(value, (int, float)) and value >= 0:
            entry[key] = round(float(value))
    if len(entry) > 1:
        with _LOCK:
            _SAMPLES.append(entry)


def _p50(values: list[float]) -> int | None:
    return round(statistics.median(values)) if values else None


def snapshot() -> dict:
    with _LOCK:
        samples = list(_SAMPLES)
    p50 = {
        key: _p50([s[key] for s in samples if key in s])
        for key in ("brain_ms", "first_audio_ms", "total_ms")
    }
    return {"samples": samples[-10:], "count": len(samples), "p50": p50}


def clear() -> None:
    with _LOCK:
        _SAMPLES.clear()
