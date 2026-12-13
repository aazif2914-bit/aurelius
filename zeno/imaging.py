"""Image generation: OpenAI when a key is configured, else the free
Pollinations endpoint (no key). Saves into data/images/ and returns the path.
"""
from __future__ import annotations

import base64
import re
import time
from pathlib import Path
from urllib.parse import quote

import requests

from .config import DATA_DIR, resolve_key

IMAGES_DIR = DATA_DIR / "images"


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "image").lower()).strip("-")
    return ((s or "image")[:40])


def generate_image(prompt: str) -> dict:
    prompt = (prompt or "").strip()
    if not prompt:
        return {"ok": False, "detail": "prompt required"}
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    path = IMAGES_DIR / f"{_slug(prompt)}_{int(time.time())}.jpg"
    key = resolve_key("openai")
    try:
        if key:
            r = requests.post("https://api.openai.com/v1/images/generations",
                              json={"model": "dall-e-3", "prompt": prompt, "n": 1, "size": "1024x1024"},
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                              timeout=120)
            r.raise_for_status()
            b64 = (((r.json() or {}).get("data") or [{}])[0] or {}).get("b64_json")
            if not b64:
                return {"ok": False, "detail": "image API returned no image data"}
            path.write_bytes(base64.b64decode(b64))
            return {"ok": True, "path": str(path), "source": "openai-dall-e-3"}
        r = requests.get(f"https://image.pollinations.ai/prompt/{quote(prompt)}",
                         params={"width": 1024, "height": 1024},
                         headers={"User-Agent": "Mozilla/5.0 (ZENO imaging)"}, timeout=120)
        r.raise_for_status()
        if not (r.headers.get("Content-Type", "").startswith("image/") or r.content[:2] in (b"\xff\xd8", b"\x89P")):
            return {"ok": False, "detail": f"image endpoint returned non-image ({r.headers.get('Content-Type')})"}
        path.write_bytes(r.content)
        return {"ok": True, "path": str(path), "source": "pollinations (free)"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"image generation failed: {str(e)[:250]}"}
