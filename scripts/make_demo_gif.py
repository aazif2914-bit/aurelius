#!/usr/bin/env python3
"""Generate assets/demo.gif from LIVE dashboard screenshots (Playwright +
system Chrome). Run `python main.py service` first on :8765, then:
    python scripts/make_demo_gif.py
Honest tour: real operations, approvals, connections and voice views.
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
CAPTIONS = ["ZENO / Operations", "Review before execution", "Your providers, your keys", "Choose your voice"]


def main() -> int:
    from PIL import Image, ImageDraw

    from zeno.browser_profile import chrome_executable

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
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        page.goto(URL, timeout=60000)
        page.locator('#connection-status').filter(has_text='Zeno is connected').wait_for()
        page.evaluate('document.fonts.ready')
        page.locator('#dismiss-star').click()
        page.screenshot(path=str(ROOT / 'assets' / 'workspace.png'))
        for index, view in enumerate(['home','approvals','connections','voice']):
            page.goto(URL + '#' + view)
            page.locator('#view-' + view).wait_for(state='visible')
            page.wait_for_load_state('networkidle')
            shot = tmp / f'frame{index}.png'
            page.screenshot(path=str(shot)); frames.append(shot)
        browser.close()
    imgs = []
    for shot, caption in zip(frames, CAPTIONS):
        im = Image.open(shot).convert("RGB")
        im = im.resize((1008, 700))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 668, 1008, 700], fill=(9, 14, 19))
        d.text((18, 678), caption, fill=(218, 162, 103))
        imgs.append(im)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    imgs[0].save(OUT, save_all=True, append_images=imgs[1:],
                 duration=1100, loop=0, optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, {len(imgs)} frames)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
