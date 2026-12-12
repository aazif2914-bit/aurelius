"""Screen awareness: screenshot -> vision (service/Gemini/Claude) or local OCR.

Order: OpenCode service vision (keyless, multimodal session attachment)
-> filled direct key with vision (gemini/claude/openai) -> local OCR
(pytesseract if installed) -> honest "I cannot read that" abstention.
Screenshots are processed in memory and not kept on disk by default.
"""
from __future__ import annotations

import base64
import hashlib
import io
import time

from .config import load_settings, resolve_key
from .providers.base import ProviderError
from .providers.direct import call_direct
from .providers.opencode_service import call_service

_last_capture: dict = {"hash": "", "at": 0.0, "ocr": ""}


def grab_png() -> bytes:
    """Capture the primary screen as PNG bytes (Pillow). Raises if unavailable."""
    from PIL import ImageGrab  # deferred: core dep, but keep import errors clear

    img = ImageGrab.grab()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def screen_hash(png: bytes) -> str:
    return hashlib.sha256(png).hexdigest()[:16]


def changed_since_last(png: bytes) -> bool:
    return screen_hash(png) != _last_capture["hash"]


def ocr_text(png: bytes) -> str:
    try:
        import pytesseract  # optional dep
        from PIL import Image
    except Exception:
        return ""
    try:
        return pytesseract.image_to_string(Image.open(io.BytesIO(png))).strip()
    except Exception:
        return ""


def describe_screen(question: str = "Describe anything important or actionable visible on this screen.",
                    memory=None) -> dict:
    """Return {text, via, ocr, sources}. Never invents: falls back to OCR text."""
    png = grab_png()
    ocr = ocr_text(png)
    _last_capture.update(hash=screen_hash(png), at=time.time(), ocr=ocr)
    b64 = base64.b64encode(png).decode()
    prompt = (
        f"{question} Answer ONLY from what is visibly on screen. "
        "If text is illegible or absent, say so. Quote visible text where relevant."
    )
    errors = []
    # 1) keyless service vision
    no_image_markers = ("no_image", "no image is attached", "no screenshot is attached",
                        "i don't see an image", "i cannot see any image")
    try:
        res = call_service(prompt, None, load_settings().get("default_model") or "",
                           image_b64=b64)
        content = res.get("content") or ""
        if content and not any(mk in content.lower() for mk in no_image_markers):
            return {"text": content, "via": res.get("via"), "ocr": ocr,
                    "sources": [{"text": ocr[:2000] or content[:2000],
                                   "source": "screen"}]}
        errors.append(f"service-vision: no image seen ({content[:80]})")
    except ProviderError as e:
        errors.append(f"service-vision: {e}")
    # 2) filled vision-capable direct keys
    for p in ("gemini", "claude", "openai"):
        if resolve_key(p):
            try:
                res = call_direct(p, prompt, None, image_b64=b64)
                if res.get("content"):
                    return {"text": res["content"], "via": res.get("via"), "ocr": ocr,
                            "sources": [{"text": ocr[:2000] or res["content"][:2000],
                                           "source": "screen"}]}
            except ProviderError as e:
                errors.append(f"{p}: {e}")
    # 3) OCR-only grounded mode
    if ocr:
        return {"text": f"I can read this text on screen, Boss:\n{ocr[:4000]}",
                "via": "ocr", "ocr": ocr,
                "sources": [{"text": ocr, "source": "screen-ocr"}]}
    return {"text": "I looked at the screen, Boss, but I cannot read it reliably "
                    "and no vision model is available. Fill a Gemini key in the "
                    "Keys Hub (free via AI Studio) or keep the desktop app open.",
            "via": "abstain", "ocr": "", "sources": []}
