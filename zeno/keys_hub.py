"""API Keys Hub: fillable key store + status + connectivity tests."""
from __future__ import annotations

import requests

from .config import PROVIDER_NAMES, custom_endpoint, key_status, resolve_key
from .providers.direct import OPENAI_COMPAT

TEST_URLS = {
    "openai": "https://api.openai.com/v1/models",
    "groq": "https://api.groq.com/openai/v1/models",
    "deepseek": "https://api.deepseek.com/v1/models",
    "openrouter": "https://openrouter.ai/api/v1/models",
    "nvidia": "https://integrate.api.nvidia.com/v1/models",
    "opencode": "https://opencode.ai/zen/v1/models",
}


def status_lines() -> str:
    st = key_status()
    lines = ["API KEYS HUB — fill keys in dashboard or: keys set <provider> <key>"]
    labels = {"gemini": "Google Gemini", "openai": "OpenAI", "claude": "Anthropic Claude",
              "groq": "Groq", "deepseek": "DeepSeek", "openrouter": "OpenRouter",
              "nvidia": "NVIDIA NIM", "opencode": "OpenCode Console",
              "meta": "Meta / Instagram (own account)", "custom": "Custom endpoint"}
    for name in PROVIDER_NAMES:
        lines.append(f"• {labels.get(name, name)}: {st[name]}")
    ep = custom_endpoint()
    if ep["base_url"]:
        lines.append(f"  custom base: {ep['base_url']}  model: {ep['model'] or '(unset)'}")
    return "\n".join(lines)


def test_keys(keys: dict | None = None, *, models_only: bool = False, provider: str | None = None) -> tuple[bool, str]:
    """Ping each filled provider. Returns (all_ok, report)."""
    keys = keys or {}
    lines, all_ok = [], True
    for name in PROVIDER_NAMES:
        if provider and name != provider:
            continue
        if models_only and name == "meta":
            continue
        key = (keys.get(f"{name}_api_key") or keys.get(name) or resolve_key(name) or "").strip()
        if not key:
            lines.append(f"{name}: not filled")
            continue
        url = TEST_URLS.get(name)
        if name == "custom":
            ep = custom_endpoint()
            url = (ep["base_url"].rstrip("/") + "/models") if ep["base_url"] else ""
            if not ep["base_url"]:
                lines.append("custom: FAILED (add the base URL in the Keys Hub, e.g. https://api.example.com/v1)")
                all_ok = False
                continue
        if name == "gemini":
            url = "https://generativelanguage.googleapis.com/v1beta/models"
            ok = _ping(url, params={"key": key})
        elif name == "meta":
            from .meta_api import test_token
            ok = test_token(key)
        elif name == "claude":
            ok = _ping("https://api.anthropic.com/v1/models",
                       headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
        elif url:
            ok = _ping(url, headers={"Authorization": f"Bearer {key}"})
        else:
            ok = False
        lines.append(f"{name}: {'OK' if ok else 'FAILED'}")
        all_ok = all_ok and ok
    return all_ok, "\n".join(lines)


def _ping(url: str, headers=None, params=None) -> bool:
    try:
        return requests.get(url, headers=headers, params=params, timeout=20).status_code < 400
    except Exception:
        return False
