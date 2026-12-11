#!/usr/bin/env python3
"""Generate assets/demo.gif from LIVE dashboard screenshots (Playwright +
system Chrome). Run `python main.py service` first on :8765, then:
    python scripts/make_demo_gif.py
Honest tour: real panel, real orb animation frames, captioned steps.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT = ROOT / "assets" / "demo.gif"
URL = "http://127.0.0.1:8765/"
CAPTIONS = [
    "Enjoying AURELIUS? Star it on GitHub",
    "War Room orb + live system insights",
    "Keys Hub, voice picker, autostart - one panel",
    "AURELIUS - github.com/aazif2914-bit/aurelius",
]


def main() -> int:
    from PIL import Image, ImageDraw

    from aurelius.browser_profile import chrome_executable

    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("playwright missing: pip install playwright")
        return 1
    frames: list[Path] = []
    tmp = ROOT / "data" / "demo_frames"
    tmp.mkdir(parents=True, exist_ok=True)
    exe = chrome_executable()
    with sync_playwright() as pw:
        kwargs = {"headless": True}
        if exe:
            kwargs["executable_path"] = exe
        else:
            kwargs["channel"] = "chrome"
        browser = pw.chromium.launch(**kwargs)
        ctx = browser.new_context(viewport={"width": 1100, "height": 750})
        page = ctx.new_page()
        page.goto(URL, timeout=60000)
        page.wait_for_timeout(1200)
        # Frame 1: star notice bar visible (first 10s, fresh profile)
        shot = tmp / "frame0.png"
        page.screenshot(path=str(shot)); frames.append(shot)
        # Let data load, then tour: orb/insights -> keys/voice -> top
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        page.wait_for_timeout(3500)
        page.evaluate("window.scrollTo(0, document.getElementById('orb').offsetTop - 40)")
        page.wait_for_timeout(1200)
        shot = tmp / "frame1.png"
        page.screenshot(path=str(shot)); frames.append(shot)
        page.evaluate("window.scrollTo(0, document.getElementById('keys').offsetTop - 40)")
        page.wait_for_timeout(1000)
        shot = tmp / "frame2.png"
        page.screenshot(path=str(shot)); frames.append(shot)
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(800)
        shot = tmp / "frame3.png"
        page.screenshot(path=str(shot)); frames.append(shot)
        browser.close()
    imgs = []
    for shot, caption in zip(frames, CAPTIONS):
        im = Image.open(shot).convert("RGB")
        im = im.resize((880, 600))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 560, 880, 600], fill=(4, 18, 11))
        d.text((18, 574), caption, fill=(52, 211, 153))
        imgs.append(im)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    imgs[0].save(OUT, save_all=True, append_images=imgs[1:],
                 duration=1100, loop=0, optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, {len(imgs)} frames)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
