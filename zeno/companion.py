"""Companion mode: always-on ears + spoken replies.

One place to start/stop the background listening service and to expose
settings the dashboard reads. The heavy audio work lives in `ears`; this
module only decides whether companion mode should run and reports honest
status (engine, wake word, last heard phrase, last reply).
"""
from __future__ import annotations

from .config import companion_settings, set_companion
from .ears import (companion_status, start_companion, start_wake_service,
                   stop_companion, stop_wake_service, streaming_status)

__all__ = [
    "companion_settings", "set_companion", "ensure_started", "start",
    "stop", "status",
]


def start(brain) -> dict:
    """Start background ears (idempotent). Returns an honest status dict."""
    return start_companion(brain)


def stop() -> dict:
    return stop_companion()


def ensure_started(brain) -> dict:
    """Start if always_listening is enabled; never raises."""
    try:
        if not companion_settings().get("always_listening", True):
            return {"ok": False, "detail": "companion listening is off in settings"}
        return start(brain)
    except Exception as e:  # noqa: BLE001 - companion must never stop the app
        return {"ok": False, "detail": f"companion could not start: {str(e)[:160]}"}


def status() -> dict:
    data = companion_status()
    data["settings"] = companion_settings()
    data["stream"] = streaming_status()
    return data
