"""Watch a YouTube video, extract its design, build an original website.

Pipeline (original implementation): learn the video (captions -> sourced
facts, existing learning pipeline) + sampled frames (thumbnail always,
yt-dlp/ffmpeg frames when available) -> vision design notes per frame ->
LLM generates an original one-page site in that style -> written under
data/sites/<slug>/ and opened as a preview. Builds run as background jobs
so voice commands ack instantly and announce completion when ready.
Designs are inspired-by rebuilds: layout/style language only, never the
source video's copyrighted assets or verbatim copy.
"""
from __future__ import annotations

import base64
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

from .config import DATA_DIR, load_settings, resolve_key
from .providers.base import ProviderError
from .providers.router import call_brain

_jobs: dict = {"status": "idle", "kind": "", "detail": "", "path": "",
               "url": "", "title": "", "started_at": 0.0, "finished_at": 0.0}
_jobs_lock = threading.Lock()


def last_job() -> dict:
    with _jobs_lock:
        return dict(_jobs)


def _set_job(**kw) -> None:
    with _jobs_lock:
        _jobs.update(kw)


def slugify(text: str, fallback: str = "site") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:48].strip("-") or fallback


def _unique_site_dir(title: str) -> Path:
    base = DATA_DIR / "sites" / slugify(title)
    if (base / "index.html").exists():
        base = base.with_name(f"{base.name}-{time.strftime('%H%M%S')}")
    base.mkdir(parents=True, exist_ok=True)
    return base


def extract_frames(url: str, work_dir: Path, max_frames: int = 5) -> list[Path]:
    """Thumbnail (always) + sampled video frames via yt-dlp/ffmpeg when present."""
    from .learning import youtube_video_id

    frames: list[Path] = []
    vid = youtube_video_id(url) or ""
    work_dir.mkdir(parents=True, exist_ok=True)
    if vid:
        thumb = work_dir / f"thumb_{vid}.jpg"
        try:
            r = requests.get(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", timeout=25)
            if r.status_code == 200 and len(r.content) > 5000:
                thumb.write_bytes(r.content)
                frames.append(thumb)
        except Exception:
            pass
    exe_cmd: list[str] = []
    ytdlp = shutil.which("yt-dlp")
    if ytdlp:
        exe_cmd = [ytdlp]
    else:
        try:
            import yt_dlp  # noqa: F401

            exe_cmd = [sys.executable, "-m", "yt_dlp"]
        except Exception:
            exe_cmd = []
    ffmpeg = shutil.which("ffmpeg")
    if exe_cmd and ffmpeg and vid:
        video_file = work_dir / "video.mp4"
        try:
            subprocess.run(
                [*exe_cmd, "-f", "bv*[height<=360]+ba/besta[height<=360]/worst",
                 "--merge-output-format", "mp4", "-o", str(video_file), url],
                capture_output=True, text=True, timeout=300)
        except Exception:
            pass
        if video_file.exists() and video_file.stat().st_size > 10000:
            duration = 0.0
            ffprobe = shutil.which("ffprobe")
            if ffprobe:
                try:
                    pr = subprocess.run(
                        [ffprobe, "-v", "error", "-show_entries", "format=duration",
                         "-of", "csv=p=0", str(video_file)],
                        capture_output=True, text=True, timeout=30)
                    duration = float((pr.stdout or "0").strip() or 0)
                except Exception:
                    duration = 0.0
            offsets = [5.0, 30.0, 60.0, 90.0] if not duration else \
                [max(1.0, duration * p) for p in (0.08, 0.35, 0.6, 0.85)]
            for i, at in enumerate(offsets):
                frame = work_dir / f"frame{i}.jpg"
                try:
                    subprocess.run(
                        [ffmpeg, "-y", "-ss", f"{at:.1f}", "-i", str(video_file),
                         "-frames:v", "1", "-q:v", "3", str(frame)],
                        capture_output=True, text=True, timeout=60)
                except Exception:
                    continue
                if frame.exists() and frame.stat().st_size > 3000:
                    frames.append(frame)
    return frames[:max_frames]


def describe_frame(path: Path) -> str:
    """Vision-describe one frame's design (service vision, then direct keys)."""
    from .providers.direct import call_direct
    from .providers.opencode_service import call_service
    from .screen import _vision_png

    try:
        b64 = base64.b64encode(_vision_png(path.read_bytes())).decode()
    except Exception:
        return ""
    prompt = ("Describe the visual design shown in this frame for rebuilding a "
              "similar website: layout, sections, colors, typography style, "
              "imagery and UI elements. Concise bullet points, only what is visible.")
    model = load_settings().get("default_model") or ""
    try:
        res = call_service(prompt, None, model, image_b64=b64)
        if res.get("content"):
            return str(res["content"])[:1500]
    except Exception:
        pass
    for p in ("gemini", "claude", "openai"):
        if resolve_key(p):
            try:
                res = call_direct(p, prompt, None, image_b64=b64)
                if res.get("content"):
                    return str(res["content"])[:1500]
            except Exception:
                continue
    return ""


def _extract_html(text: str) -> str:
    m = re.search(r"```html\s*(.*?)```", text or "", re.S | re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"(<!DOCTYPE html.*)</html>\s*$", text or "", re.S | re.I)
    if m:
        return m.group(1).strip()
    return ""


def generate_site_html(title: str, context_text: str, design_notes: str = "") -> str:
    """Ask the brain router for one complete original HTML page."""
    prompt = (
        f"Build a complete, original, responsive one-page website as a single "
        f"HTML file with inline CSS and JS. Title: {title}\n\n"
        f"DESIGN NOTES FROM VIDEO FRAMES:\n{design_notes or '(none)'}\n\n"
        f"SOURCE MATERIAL (write original copy inspired by these topics; do "
        f"not copy text verbatim):\n{(context_text or '')[:6000]}\n\n"
        "Output ONLY one ```html code block with the full page "
        "(<!DOCTYPE html> ... </html>): hero, features/about, a grid section, "
        "benefits or testimonials, call-to-action and footer. Modern clean "
        "design, semantic HTML, mobile-friendly, no external images "
        "(CSS gradients/shapes instead), labelled controls."
    )
    res = call_brain(prompt, system="You are ZENO, Boss's web builder. "
                                   "Output only the requested HTML code block.")
    return _extract_html(str(res.get("content") or ""))


def _template_fallback(title: str, memory) -> dict:
    from .commerce2 import forge_site

    facts = [r["text"] for r in memory.recall(title, limit=8)] if memory else []
    return forge_site(title, facts)


def watch_and_build(memory, url: str) -> dict:
    """Learn a YouTube video, read its design from frames, build the site."""
    from .learning import _yt_transcript, _yt_video_meta, learn_youtube_video, youtube_video_id

    vid = youtube_video_id(url or "")
    if not vid:
        return {"ok": False, "detail": "not a recognisable YouTube URL", "path": ""}
    try:
        learned = learn_youtube_video(memory, url)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:200], "path": ""}
    try:
        title, _ = _yt_video_meta(vid)
    except Exception:
        title = ""
    title = (title or learned.get("title") or f"Video {vid}").strip()
    transcript = ""
    try:
        transcript = _yt_transcript(vid) or ""
    except Exception:
        transcript = ""
    work = DATA_DIR / "video_build" / vid
    try:
        frames = extract_frames(url, work)
    except Exception:
        frames = []
    notes = []
    for frame in frames[:4]:
        note = describe_frame(frame)
        if note:
            notes.append(note)
    design_notes = "\n---\n".join(notes)
    html = ""
    try:
        html = generate_site_html(title, transcript or title, design_notes)
    except Exception:
        html = ""
    if html and "<html" in html.lower():
        site_dir = _unique_site_dir(title)
        index = site_dir / "index.html"
        index.write_text(html, encoding="utf-8")
        return {"ok": True, "path": str(index), "url": index.as_uri(),
                "via": "llm", "title": title, "frames": len(frames),
                "facts": int(learned.get("facts") or 0),
                "detail": f"built from {len(frames)} frame(s), {len(notes)} design read(s)"}
    forged = _template_fallback(title, memory)
    index = str(forged.get("path") or "")
    return {"ok": True, "path": index,
            "url": Path(index).as_uri() if index else "",
            "via": "template", "title": title, "frames": len(frames),
            "facts": int(learned.get("facts") or 0),
            "detail": "AI generation unavailable — template page forged from video facts"}


def build_website(topic: str, memory=None) -> dict:
    """Build a website for a topic: OpenCode dev task, LLM fallback, template last."""
    title = (topic or "").strip()
    if not title:
        return {"ok": False, "detail": "no website topic given", "path": ""}
    site_dir = _unique_site_dir(title)
    from .devtools import run_dev_task

    prompt = (f"Create a complete, modern, responsive one-page website for: "
              f"{title}. Create/edit files only inside this folder: index.html "
              f"(plus style.css/script.js only if needed). Original copy, clean "
              f"design, mobile-friendly, semantic HTML. Do not touch anything "
              f"outside this folder.")
    try:
        r = run_dev_task(prompt, cwd=str(site_dir))
    except Exception as e:  # noqa: BLE001
        r = {"ok": False, "detail": str(e)[:200]}
    index = site_dir / "index.html"
    if r.get("ok") and index.exists() and index.stat().st_size > 200:
        return {"ok": True, "path": str(index), "url": index.as_uri(),
                "via": "dev-task", "title": title, "detail": "built by OpenCode dev task"}
    facts = ""
    if memory:
        try:
            facts = " ".join(r2["text"] for r2 in memory.recall(title, limit=8))
        except Exception:
            facts = ""
    html = ""
    try:
        html = generate_site_html(title, facts or title)
    except Exception:
        html = ""
    if html and "<html" in html.lower():
        index.write_text(html, encoding="utf-8")
        return {"ok": True, "path": str(index), "url": index.as_uri(),
                "via": "llm", "title": title,
                "detail": "built by ZENO generator (dev task unavailable)"}
    forged = _template_fallback(title, memory)
    forged_path = str(forged.get("path") or "")
    return {"ok": bool(forged_path), "path": forged_path,
            "url": Path(forged_path).as_uri() if forged_path else "",
            "via": "template", "title": title,
            "detail": "template page forged from stored facts"}


def _finish_job(kind: str, result: dict, brain=None) -> None:
    ok = bool(result.get("ok"))
    _set_job(status="done" if ok else "failed", kind=kind,
             detail=str(result.get("detail") or ("ready" if ok else "failed"))[:300],
             path=str(result.get("path") or ""), url=str(result.get("url") or ""),
             title=str(result.get("title") or ""), finished_at=time.time())
    speech = ""
    if ok and result.get("path"):
        try:
            from .workstation import open_url

            open_url(str(result.get("url") or Path(str(result["path"])).as_uri()))
        except Exception:
            pass
        speech = f"Website ready, Boss: {result.get('title') or 'your site'} is open in the browser."
    elif not ok:
        speech = f"Boss, the website build failed: {str(result.get('detail') or '')[:140]}"
    if speech and brain is not None and getattr(brain, "voice_on", False) is True:
        try:
            brain._speaking = True
            from .voice import speak as _speak

            _speak(speech, getattr(brain, "voice_profile", None))
        except Exception:
            pass
        finally:
            try:
                brain._speaking = False
            except Exception:
                pass


def _run_job(kind: str, fn, brain=None) -> None:
    try:
        result = fn()
    except Exception as e:  # noqa: BLE001
        result = {"ok": False, "detail": str(e)[:250], "path": ""}
    _finish_job(kind, result, brain=brain)


def start_watch_and_build(brain, memory, url: str) -> threading.Thread:
    _set_job(status="running", kind="watch-and-build",
             detail=f"Watching video and building: {url}", path="", url="",
             title="", started_at=time.time(), finished_at=0.0)

    def _job() -> dict:
        result = watch_and_build(memory, url)
        try:
            memory.audit("video_build", "watch_and_build",
                         f"{result.get('ok')} {result.get('path', '')}")
        except Exception:
            pass
        return result

    thread = threading.Thread(target=_run_job, args=("watch-and-build", _job, brain),
                              daemon=True, name="zeno-video-build")
    thread.start()
    return thread


def start_build_website(brain, memory, topic: str) -> threading.Thread:
    _set_job(status="running", kind="build-website",
             detail=f"Building website: {topic}", path="", url="",
             title=topic, started_at=time.time(), finished_at=0.0)

    def _job() -> dict:
        result = build_website(topic, memory)
        try:
            memory.audit("video_build", "build_website",
                         f"{result.get('ok')} {result.get('path', '')}")
        except Exception:
            pass
        return result

    thread = threading.Thread(target=_run_job, args=("build-website", _job, brain),
                              daemon=True, name="zeno-build-website")
    thread.start()
    return thread
