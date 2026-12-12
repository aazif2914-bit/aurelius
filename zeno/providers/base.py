"""Shared provider plumbing."""
from __future__ import annotations


class ProviderError(RuntimeError):
    def __init__(self, kind: str, message: str, retry_after_s: float | None = None):
        super().__init__(message)
        self.kind = kind  # free_limit | unavailable | bad_reply | persona_leak | auth
        self.retry_after_s = retry_after_s


def is_free_limit_text(text: str) -> bool:
    t = (text or "").lower()
    return "free usage limit" in t or "free models work in opencode" in t or \
        "rate_limit" in t or "rate limit" in t


def finish(text: str, model: str, via: str) -> dict:
    return {"content": (text or "").strip(), "model": model, "via": via, "tool_calls": []}
