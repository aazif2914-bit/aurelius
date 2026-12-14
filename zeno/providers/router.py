"""Transport router: mode auto/service/local/direct with fallbacks.

Order (auto): desktop service session -> service generate -> local ladder
-> direct providers that have keys (gemini, claude, openai, ...).
"""
from __future__ import annotations

from ..config import load_settings, resolve_key
from ..persona import SYSTEM_PROMPT, is_persona_leak
from .base import ProviderError
from .direct import call_direct
from .opencode_local import call_local
from .opencode_service import call_service

DIRECT_ORDER = ("gemini", "claude", "openai", "groq", "deepseek", "openrouter", "nvidia", "opencode", "custom")


def call_brain(prompt: str, system: str | None = None, tools=None,
               image_b64: str | None = None, model: str | None = None,
               provider: str | None = None, mode: str | None = None) -> dict:
    cfg = load_settings()
    mode = (mode or cfg.get("mode") or "auto").lower()
    system = system if system is not None else SYSTEM_PROMPT
    model_id = model or cfg.get("default_model") or "muse-ember-1.1-free"
    errors: list[str] = []

    def try_direct(p: str):
        return call_direct(p, prompt, system, tools=tools, image_b64=image_b64)

    if provider:  # explicit direct provider wins
        return try_direct(provider)
    if mode == "direct":
        for p in DIRECT_ORDER:
            if resolve_key(p):
                try:
                    return try_direct(p)
                except ProviderError as e:
                    errors.append(str(e))
        raise ProviderError("auth", "direct mode: no filled key worked. " + "; ".join(errors))

    if mode in ("auto", "service"):
        try:
            return call_service(prompt, system, model_id, image_b64=image_b64, tools=tools)
        except Exception as e:  # noqa: BLE001 - any transport failure falls through
            errors.append(f"service: {e}")
            if mode == "service":
                raise ProviderError("unavailable", f"service: {e}")
    if mode == "local" and image_b64:
        raise ProviderError("unavailable", "local OpenCode transport does not support image input")
    if mode in ("auto", "local") and not image_b64:
        try:
            return call_local(prompt, system, cfg.get("free_models") or [model_id],
                              cfg.get("local_url") or "", tools=tools)
        except Exception as e:  # noqa: BLE001
            errors.append(f"local: {e}")
            if mode == "local":
                raise ProviderError("unavailable", f"local: {e}")
    # auto fallback: any filled direct key
    for p in DIRECT_ORDER:
        if resolve_key(p):
            try:
                res = try_direct(p)
                if res.get("content") and not tools and is_persona_leak(res["content"]):
                    errors.append(f"{p}: persona leak")
                    continue
                return res
            except Exception as e:  # noqa: BLE001
                errors.append(f"{p}: {e}")
    raise ProviderError("unavailable", "All transports failed: " + " | ".join(errors))
