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


def _download_video(url: str, work_dir: Path) -> Path | None:
    """Download a <=360p mp4 via yt-dlp (PATH or module) into work_dir."""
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
    if not exe_cmd:
        return None
    video_file = work_dir / "video.mp4"
    try:
        subprocess.run(
            [*exe_cmd, "-f", "bv*[height<=360]+ba/besta[height<=360]/worst",
             "--merge-output-format", "mp4", "-o", str(video_file), url],
            capture_output=True, text=True, timeout=600)
    except Exception:
        return None
    if video_file.exists() and video_file.stat().st_size > 10000:
        return video_file
    return None


def _prepare_clip(video_file: Path, out: Path, max_seconds: float) -> Path | None:
    """Trim/transcode a short clip (ultrafast 360p) for native video models."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return video_file if video_file.stat().st_size <= 18_000_000 else None
    try:
        subprocess.run(
            [ffmpeg, "-y", "-i", str(video_file), "-t", f"{max_seconds:.0f}",
             "-vf", "scale=640:-2", "-c:v", "libx264", "-preset", "ultrafast",
             "-c:a", "aac", str(out)],
            capture_output=True, text=True, timeout=300)
    except Exception:
        return None
    if out.exists() and out.stat().st_size > 10000:
        return out
    return None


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
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg and vid:
        video_file = _download_video(url, work_dir)
        if video_file is not None:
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


_VIDEO_IGNORE_MARKERS = (
    "no video", "no file attached", "cannot see the video", "can't see the video",
    "no attachment", "i don't see a video", "i do not see a video",
    "video is not attached", "no media attached",
)

_LEARN_PROMPT = (
    "Watch this video carefully and write learning notes for the viewer. "
    "Structure: (1) what is shown on screen at each stage with timestamps, "
    "(2) key concepts explained, (3) step-by-step actions or code/settings "
    "visible on screen, (4) main takeaways. Be specific: quote important "
    "on-screen text/code. If you cannot see any video, say exactly: "
    "'I cannot see the video'."
)


def describe_video_native(video_path: Path, transcript: str = "") -> tuple[str, str]:
    """Try true video understanding; return (notes, via) or ('', '').

    Order: Gemini direct video (needs a Gemini key) -> OpenCode desktop
    service session with a video attachment (verified: responses that say
    they cannot see a video, or are empty, are treated as failures because
    the service silently drops unsupported attachment shapes).
    """
    prompt = _LEARN_PROMPT
    if transcript:
        prompt += f"\n\nTranscript excerpt (for context):\n{transcript[:3500]}"
    # 1) Gemini direct video (trimmed clip, inline base64).
    if resolve_key("gemini"):
        clip = _prepare_clip(video_path, video_path.with_name("clip_gemini.mp4"), 180)
        if clip is not None and clip.stat().st_size <= 18_000_000:
            try:
                from .providers.direct import call_direct_video

                res = call_direct_video(
                    prompt, base64.b64encode(clip.read_bytes()).decode())
                text = str(res.get("content") or "").strip()
                if text and not any(mk in text.lower() for mk in _VIDEO_IGNORE_MARKERS):
                    return text[:6000], "gemini-video"
            except Exception:
                pass
    # 2) Desktop service session with video attachment (small clip only).
    clip = _prepare_clip(video_path, video_path.with_name("clip_service.mp4"), 90)
    if clip is not None and clip.stat().st_size <= 8_000_000:
        try:
            from .providers.opencode_service import call_service

            res = call_service(
                prompt, None, load_settings().get("default_model") or "",
                video_b64=base64.b64encode(clip.read_bytes()).decode(),
                video_mime="video/mp4", deadline_s=240)
            text = str(res.get("content") or "").strip()
            if text and not any(mk in text.lower() for mk in _VIDEO_IGNORE_MARKERS):
                return text[:6000], "service-video"
        except Exception:
            pass
    return "", ""


def watch_and_learn(memory, url: str) -> dict:
    """Watch a YouTube video and learn it: captions + (native video | frames).

    Saves timestamped structured notes as sourced memory facts so later
    questions (`memory about ...`, chat) answer from what was seen/learned.
    Returns {ok, title, via, facts, detail, speak}.
    """
    from .learning import _yt_transcript, _yt_video_meta, learn_youtube_video, youtube_video_id

    vid = youtube_video_id(url or "")
    if not vid:
        return {"ok": False, "detail": "not a recognisable YouTube URL", "path": ""}
    try:
        learned = learn_youtube_video(memory, url)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:200], "path": ""}
    title = _video_title(url, vid)
    title = (title or f"Video {vid}").strip()
    transcript = ""
    try:
        transcript = _yt_transcript(vid) or ""
    except Exception:
        transcript = ""
    work = DATA_DIR / "video_build" / vid
    work.mkdir(parents=True, exist_ok=True)
    notes, via = "", ""
    video_file = _download_video(url, work)
    if video_file is not None:
        try:
            notes, via = describe_video_native(video_file, transcript)
        except Exception:
            notes, via = "", ""
    if not notes:
        frames: list[Path] = []
        try:
            frames = extract_frames(url, work)
        except Exception:
            frames = []
        frame_notes = []
        for frame in frames[:4]:
            note = describe_frame(frame)
            if note:
                frame_notes.append(note)
        if frame_notes:
            notes = "\n---\n".join(frame_notes)
            via = "frames"
    facts_added = 0
    if notes:
        chunks = [notes[i:i + 1200] for i in range(0, len(notes), 1200)][:4]
        for i, chunk in enumerate(chunks, 1):
            memory.remember(f"Video lesson — {title} [{i}]: {chunk}",
                            source=url, topic="video-lesson")
            facts_added += 1
        memory.remember(f"Video lesson summary — {title}: {notes[:500]}",
                        source=url, topic="video-lesson")
        facts_added += 1
    if transcript and not notes:
        memory.remember(f"Video lesson (captions) — {title}: {transcript[:1200]}",
                        source=url, topic="video-lesson")
        facts_added += 1
        via = via or "captions"
    ok = bool(notes or transcript or learned.get("facts"))
    return {"ok": ok, "title": title, "via": via or "captions",
            "facts": int(learned.get("facts") or 0) + facts_added,
            "detail": (f"learned via {via or 'captions'}: {facts_added} visual note(s), "
                       f"{learned.get('facts') or 0} caption fact(s)"),
            "path": "",
            "speak": (f"Learned, Boss: {title}. Ask me anything about it." if ok
                      else f"Boss, I could not learn that video: {title}")}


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


def _video_title(url: str, vid: str) -> str:
    """Best-effort video title: page scrape first, yt-dlp info second."""
    try:
        from .learning import _yt_video_meta

        title, _ = _yt_video_meta(vid)
        if title:
            return title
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
    if exe_cmd:
        try:
            import json as _json

            pr = subprocess.run([*exe_cmd, "-j", "--skip-download", "--no-playlist", url],
                                capture_output=True, text=True, timeout=90)
            for line in (pr.stdout or "").splitlines():
                try:
                    info = _json.loads(line)
                except Exception:
                    continue
                if info.get("title"):
                    return str(info["title"])[:200]
        except Exception:
            pass
    return ""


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
    title = _video_title(url, vid)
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
    if result.get("speak"):
        speech = str(result["speak"])
    elif ok and not result.get("path"):
        speech = f"Done, Boss: {str(result.get('detail') or '')[:120]}"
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


def start_watch_and_learn(brain, memory, url: str) -> threading.Thread:
    _set_job(status="running", kind="watch-and-learn",
             detail=f"Watching and learning: {url}", path="", url="",
             title="", started_at=time.time(), finished_at=0.0)

    def _job() -> dict:
        result = watch_and_learn(memory, url)
        try:
            memory.audit("video_build", "watch_and_learn",
                         f"{result.get('ok')} via={result.get('via')} {result.get('title', '')}")
        except Exception:
            pass
        return result

    thread = threading.Thread(target=_run_job, args=("watch-and-learn", _job, brain),
                              daemon=True, name="zeno-watch-learn")
    thread.start()
    return thread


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
