"""Route chat to a keyed provider and coding work to OpenCode."""
from __future__ import annotations

import hashlib
import math
import re
import time

from ..config import load_settings, resolve_key
from ..persona import SYSTEM_PROMPT, is_persona_leak
from .base import ProviderError
from .direct import call_direct
from .opencode_local import call_local
from .opencode_service import call_service

DIRECT_ORDER = ("gemini", "claude", "openai", "groq", "deepseek", "openrouter", "nvidia", "opencode", "custom")
_CODING = re.compile(
    r"(?i)\b(?:debug|refactor|implement|compile|traceback|stack trace|pull request|"
    r"code review|coding task|write (?:me )?(?:some )?code|"
    r"(?:write|build|create|fix|update|review|design|edit)\b.{0,45}\b"
    r"(?:script|code|function|tests?|repo(?:sitory)?|app|website|api|bug|database|architecture))\b"
)
_cooldown: dict[tuple[str, bytes], float] = {}


def routing_purpose(text: str) -> str:
    """Classify the current request without an extra model call."""
    return "complex" if _CODING.search(text) else "chat"


def call_brain(prompt: str, system: str | None = None, tools=None,
               image_b64: str | None = None, model: str | None = None,
               provider: str | None = None, mode: str | None = None,
               purpose: str | None = None, *, text_only: bool = False) -> dict:
    cfg = load_settings()
    mode = (mode or cfg.get("mode") or "auto").lower()
    system = system if system is not None else SYSTEM_PROMPT
    model_id = model or cfg.get("default_model") or "muse-ember-1.1-free"
    errors: list[str] = []

    def ask_direct(name: str) -> dict:
        result = call_direct(name, prompt, system, tools=tools, image_b64=image_b64)
        if not result.get("content") and not result.get("tool_calls"):
            raise ProviderError("bad_reply", f"{name}: empty reply")
        if not tools and is_persona_leak(result.get("content", "")):
            raise ProviderError("persona_leak", f"{name}: assistant identity mismatch")
        return result

    if provider:
        return call_direct(provider, prompt, system, tools=tools, image_b64=image_b64)
    purpose = purpose or routing_purpose(prompt)
    if mode == "direct" or (mode == "auto" and purpose != "complex" and not tools):
        for name in DIRECT_ORDER:
            key = resolve_key(name)
            if not key:
                continue
            identity = (name, hashlib.sha256(key.encode()).digest())
            if _cooldown.get(identity, 0) > time.monotonic():
                errors.append(f"{name}: rate limit cooldown")
                if mode == "auto":
                    break
                continue
            try:
                return ask_direct(name)
            except Exception as error:
                if isinstance(error, ProviderError) and error.kind == "rate_limit":
                    delay = error.retry_after_s
                    if delay is None or not math.isfinite(delay):
                        delay = 60
                    _cooldown[identity] = time.monotonic() + max(1, delay)
                    errors.append(f"{name}: rate limited")
                else:
                    errors.append(f"{name}: API request failed")
                if mode == "auto":
                    break
        if mode == "direct":
            raise ProviderError("unavailable", "Direct mode: no configured key worked. " + "; ".join(errors))

    if text_only and (tools or image_b64):
        raise ProviderError("unavailable", "This surface supports text generation only.")
    if mode in ("auto", "service"):
        try:
            if text_only:
                return call_service(prompt, system, model_id, text_only=True)
            return call_service(prompt, system, model_id, image_b64=image_b64, tools=tools)
        except Exception as error:
            errors.append(f"OpenCode desktop: {error}")
            if mode == "service":
                raise ProviderError("unavailable", errors[-1]) from error
    if mode in ("auto", "local") and not image_b64 and not text_only:
        try:
            return call_local(prompt, system, cfg.get("free_models") or [model_id],
                              cfg.get("local_url") or "", tools=tools)
        except Exception as error:
            errors.append(f"OpenCode local: {error}")
    elif mode == "local":
        errors.append("Local OpenCode does not support images")
    raise ProviderError("unavailable", "No route answered. " + " | ".join(errors))
