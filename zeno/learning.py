"""Automated learning from watched accounts.

YouTube: channel RSS + captions (youtube-transcript-api if installed, else
yt-dlp auto-subtitles, else metadata-only). Whole channels/playlists are
supported; ingestion dedupes by video id and extracts sourced facts.

Instagram: no official API exists for other accounts. ZENO ingests
public post links you supply (caption/description visible in page meta),
and whole-account watching is an approval-gated worker that reads only
what your own logged-in browser session can see, under a strict per-run
cap. It never uses stored credentials or mass-scraping.
"""
from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

from .config import hidden_subprocess_kwargs

HEADERS = {"User-Agent": "Mozilla/5.0 (ZENO learner)"}
YT_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})")
YT_CHANNEL_RE = re.compile(r"youtube\.com/(channel/UC[\w-]+|@[\w.\-]+|c/[\w.\-]+|user/[\w.\-]+)")
IG_POST_RE = re.compile(r"instagram\.com/(?:p|reel)/([\w-]+)")
IG_HANDLE_RE = re.compile(r"instagram\.com/(@?[\w.]+)")


def youtube_video_id(url: str) -> str:
    m = YT_ID_RE.search(url or "")
    return m.group(1) if m else ""


def youtube_channel_ref(url: str) -> str:
    m = YT_CHANNEL_RE.search(url or "")
    return m.group(1) if m else ""


def instagram_post_id(url: str) -> str:
    m = IG_POST_RE.search(url or "")
    return m.group(1) if m else ""


def instagram_handle(url_or_handle: str) -> str:
    s = (url_or_handle or "").strip()
    m = IG_HANDLE_RE.search(s)
    h = m.group(1) if m else s.lstrip("@")
    return h.strip("/").split("/")[0].lstrip("@")


def _fact_sentences(text: str, limit: int = 40) -> list[str]:
    clean = " ".join((text or "").split())
    parts = re.split(r"(?<=[.!?])\s+", clean)
    out = [p.strip() for p in parts if 40 <= len(p.strip()) <= 400]
    return out[:limit]


def store_learned(memory, platform: str, external_id: str, url: str,
                  title: str, body: str) -> dict:
    """Store a knowledge item + extracted sourced facts. Dedupe by id."""
    if memory.knowledge_seen(platform, external_id):
        return {"new": False, "facts": 0}
    memory.add_knowledge(platform, external_id, url, title, body[:20000])
    n = 0
    for sent in _fact_sentences(body):
        if memory.remember(sent, source=url or platform, topic=title[:80]) > 0:
            n += 1
    memory.audit("learner", f"learn:{platform}", f"{external_id} facts={n}")
    return {"new": True, "facts": n}


# ── YouTube ────────────────────────────────────────────────────────────────

def _caption_text(path: Path) -> str:
    content = path.read_text(encoding="utf-8-sig").strip()
    if not content.startswith("WEBVTT"):
        return ""
    cues = []
    for block in re.split(r"\n[ \t]*\n", content):
        match = re.search(r"^\d[\d:.]+\s+-->\s+[^\n]+\n(.+)", block, re.M | re.S)
        if match:
            cue = " ".join(html.unescape(re.sub(r"<[^>]*>", "", match[1])).split())
            if cue and (not cues or cue != cues[-1]):
                cues.append(cue)
    return " ".join(cues)


def _yt_transcript(video_id: str) -> str:
    try:  # preferred: lightweight caption client
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore

        fetched = YouTubeTranscriptApi().fetch(video_id)
        text = " ".join(s.text for s in fetched.snippets).strip()
        if text:
            return text
    except Exception:
        pass
    tool_path = os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", "")))
    if downloader := shutil.which("yt-dlp", path=tool_path):
        try:
            with tempfile.TemporaryDirectory() as folder:
                subprocess.run(
                    [downloader, "--ignore-config", "--no-playlist", "--skip-download",
                     "--write-subs", "--write-auto-subs", "--sub-langs", "en.*",
                     "--sub-format", "vtt", "-o", "captions.%(ext)s",
                     f"https://youtube.com/watch?v={video_id}"],
                    cwd=folder, capture_output=True, timeout=35, check=True, **hidden_subprocess_kwargs())
                for path in sorted(Path(folder).glob("captions.*.vtt")):
                    if text := _caption_text(path):
                        return text
        except (OSError, UnicodeError, subprocess.SubprocessError):
            pass
    return ""


def _yt_video_meta(video_id: str) -> tuple[str, str]:
    try:
        r = requests.get(f"https://youtube.com/watch?v={video_id}",
                         headers=HEADERS, timeout=25)
        m = re.search(r'<meta property="og:title" content="(.*?)"', r.text or "")
        title = (m.group(1) if m else "")[:200]
        return title, ""
    except Exception:
        return "", ""


def learn_youtube_video(memory, url: str) -> dict:
    vid = youtube_video_id(url)
    if not vid:
        raise ValueError("not a recognisable YouTube video URL")
    if memory.youtube_captions_known(vid):
        return {"new": False, "facts": 0, "id": vid, "transcript": True, "via": "captions"}
    transcript = _yt_transcript(vid).strip()
    title, _ = _yt_video_meta(vid)
    if not title and not transcript:
        raise RuntimeError("could not fetch video title or transcript (network/captions?)")
    res = memory.save_youtube(vid, f"https://youtube.com/watch?v={vid}", title or vid,
                              transcript, _fact_sentences(transcript))
    return {**res, "id": vid}


def _channel_id_from_ref(ref: str) -> str:
    if ref.startswith("channel/UC"):
        return ref.split("/", 1)[1]
    # @handle / custom: resolve via the channel page's channelId meta.
    url = f"https://youtube.com/{ref}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=25)
        m = re.search(r'"channelId":"(UC[\w-]+)"', r.text or "") or \
            re.search(r'<link rel="canonical" href="https://www.youtube.com/channel/(UC[\w-]+)"', r.text or "")
        return m.group(1) if m else ""
    except Exception:
        return ""


def channel_recent_videos(channel_ref_url: str, cap: int = 10) -> list[str]:
    """Recent video ids for a whole channel via its public RSS feed."""
    ref = youtube_channel_ref(channel_ref_url) or channel_ref_url
    cid = _channel_id_from_ref(ref)
    if not cid:
        raise ValueError("could not resolve a channel id from that URL")
    r = requests.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}",
                     headers=HEADERS, timeout=25)
    r.raise_for_status()
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(r.text)
    ids = [e.text for e in root.findall(".//atom:id", ns) if e.text]
    vids = [i.rsplit(":video:", 1)[-1] for i in ids if ":video:" in i]
    return vids[:cap]


def learn_youtube_channel(memory, channel_url: str, cap: int = 10) -> dict:
    ids = channel_recent_videos(channel_url, cap=cap)
    total_new, total_facts = 0, 0
    for vid in ids:
        try:
            res = learn_youtube_video(memory, f"https://youtube.com/watch?v={vid}")
            total_new += 1 if res["new"] else 0
            total_facts += res.get("facts", 0)
        except Exception:
            continue
    return {"videos_checked": len(ids), "new_videos": total_new, "facts": total_facts}


# ── Instagram (links + approval-gated whole-account watcher) ──────────────

def learn_instagram_post(memory, url: str) -> dict:
    pid = instagram_post_id(url)
    if not pid:
        raise ValueError("not a recognisable Instagram post/reel URL")
    if memory.knowledge_seen("instagram", pid):
        return {"new": False, "facts": 0, "id": pid}
    title, body = "", ""
    try:
        r = requests.get(url, headers=HEADERS, timeout=25)
        html = r.text or ""
        m = re.search(r'<meta property="og:description" content="(.*?)"', html, re.S)
        body = re.sub(r"&quot;", '"', m.group(1)) if m else ""
        t = re.search(r'<meta property="og:title" content="(.*?)"', html, re.S)
        title = t.group(1)[:200] if t else ""
    except Exception:
        pass
    if not body:
        body = title or "(Instagram post — caption not visible without a logged-in session; link stored)"
    res = store_learned(memory, "instagram", pid, url, title, body)
    return {**res, "id": pid}


def watch_instagram_account(memory, handle: str, cap: int = 20) -> dict:
    """Whole-account watcher (approval-gated by caller).

    Reads the public profile page visible to a normal request and stores
    any post links found, up to `cap`. When Instagram login-walls the
    profile (the usual case), it reports honestly and ingests nothing —
    pair it with your logged-in browser profile in a future worker.
    """
    h = instagram_handle(handle)
    r = requests.get(f"https://www.instagram.com/{h}/", headers=HEADERS, timeout=25)
    html = r.text or ""
    from .browser_profile import extract_post_links
    links = extract_post_links(html, cap=cap)
    learned = 0
    for pid in links[:cap]:
        res = learn_instagram_post(memory, f"https://www.instagram.com/p/{pid}/")
        learned += 1 if res.get("new") else 0
    return {"handle": h, "visible_posts": len(links[:cap]), "new_learned": learned,
            "note": "" if links else "Profile is login-walled to automated requests; "
                                     "nothing ingested. Use post links or a logged-in browser profile."}
