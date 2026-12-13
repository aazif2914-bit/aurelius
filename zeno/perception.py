"""Phase E — perception & proactivity: gesture (local), background watch,
memory graph, proactive suggestions, routine learning (self-evolution).

All local processing. Gesture uses OpenCV/MediaPipe if installed and
degrades to motion-only or an honest message. Proactivity is read-only
analysis of memory/audit that SUGGESTS; routines only become automatic
after your approval.
"""
from __future__ import annotations

import re
import time
from collections import Counter
from pathlib import Path

from .config import DATA_DIR

GESTURE_SNAP = DATA_DIR / "gesture_last.jpg"
_bg_state: dict[str, float] = {}


# ── gesture / camera ───────────────────────────────────────────────────────

def _cv2():
    try:
        import cv2  # type: ignore
        return cv2
    except Exception:
        return None


def capture_frame() -> dict:
    cv2 = _cv2()
    if cv2 is None:
        return {"ok": False, "detail": "opencv not installed "
                                       "(pip install opencv-python)"}
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return {"ok": False, "detail": "no webcam available"}
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return {"ok": False, "detail": "camera read failed"}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(GESTURE_SNAP), frame)
    return {"ok": True, "path": str(GESTURE_SNAP)}


def motion_score(png_a: Path, png_b: Path) -> float:
    """Mean per-pixel difference 0..255 between two images (pure PIL)."""
    try:
        from PIL import Image, ImageChops, ImageStat
        a = Image.open(png_a).convert("L").resize((160, 120))
        b = Image.open(png_b).convert("L").resize((160, 120))
        diff = ImageChops.difference(a, b)
        return float(ImageStat.Stat(diff).mean[0])
    except Exception:
        return 0.0


def watch_motion(samples: int = 3, delay_s: float = 1.0) -> dict:
    """Capture N frames, report max motion between consecutive frames."""
    shots = []
    for _ in range(max(1, samples)):
        r = capture_frame()
        if not r.get("ok"):
            return r
        shots.append(DATA_DIR / f"gesture_{int(time.time()*1000)}.jpg")
        shutil_copy = GESTURE_SNAP
        import shutil as _sh
        _sh.copy(str(shutil_copy), str(shots[-1]))
        time.sleep(delay_s)
    scores = [motion_score(shots[i], shots[i + 1]) for i in range(len(shots) - 1)]
    return {"ok": True, "frames": len(shots),
            "max_motion": round(max(scores), 2) if scores else 0.0,
            "moved": bool(scores and max(scores) > 2.0)}


def watch_vision(seconds: float = 30, interval_s: float = 2.0, threshold: float = 6.0,
                 describe: bool = True) -> dict:
    """Continuous camera watch: motion events, optionally described by vision.

    Captures frames for `seconds`, compares consecutive frames, and on
    motion above threshold asks the configured vision model to describe the
    latest frame. Returns the event list (frames are kept in data/).
    """
    import base64

    total = max(1, int(seconds))
    step = max(0.2, float(interval_s))
    events: list[dict] = []
    prev: Path | None = None
    deadline = time.time() + total
    first = capture_frame()
    if not first.get("ok"):
        return first
    prev = Path(first["path"])
    while time.time() < deadline:
        time.sleep(step)
        shot = capture_frame()
        if not shot.get("ok"):
            break
        cur = Path(shot["path"])
        score = motion_score(prev, cur)
        if score > threshold:
            event = {"at": time.time(), "motion": round(score, 2), "frame": str(cur)}
            if describe:
                try:
                    from .providers.router import call_brain

                    res = call_brain(
                        "Describe what changed or is happening in this webcam frame, briefly and only from what is visible.",
                        system=None, image_b64=base64.b64encode(cur.read_bytes()).decode())
                    event["description"] = (res.get("content") or "")[:400]
                except Exception as e:  # noqa: BLE001
                    event["description"] = f"vision unavailable: {str(e)[:120]}"
            events.append(event)
        prev = cur
    return {"ok": True, "seconds": total, "events": events, "event_count": len(events)}


def anticipatory_context(memory) -> dict:
    """Context snapshot for anticipatory suggestions: habits + due items."""
    try:
        from .workstation import due_reminders
        reminders = due_reminders()
    except Exception:
        reminders = []
    return {"top_commands": top_commands(memory, limit=5),
            "proactive": proactive_suggestions(memory),
            "due_reminders": [r.get("text", "") for r in reminders],
            "facts_today": len(recall_today(memory)[0])}


def gesture_check() -> dict:
    """Hand-gesture check when MediaPipe is installed; motion fallback otherwise."""
    frame = capture_frame()
    if not frame.get("ok"):
        return frame
    try:
        import mediapipe as mp  # type: ignore
    except Exception:
        return {"ok": False, "detail": "mediapipe not installed for hand gestures "
                                       "(pip install mediapipe); motion watch available via `watch motion`",
                "frame": frame.get("path")}
    try:
        from PIL import Image

        img = Image.open(frame["path"]).convert("RGB")
        with mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=1) as hands:
            result = hands.process(_pil_to_array(img))
        hands_found = bool(result and result.multi_hand_landmarks)
        return {"ok": True, "hands": 1 if hands_found else 0,
                "detail": "hand detected" if hands_found else "no hand in frame"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:200]}


def _pil_to_array(img):
    import numpy as np

    return np.asarray(img)


# ── background monitor (folders) ───────────────────────────────────────────

def scan_folder(path: str) -> dict:
    """Report new/changed files since last scan of this folder (mtime state)."""
    p = Path(path).expanduser()
    if not p.exists():
        return {"ok": False, "detail": f"not found: {p}"}
    current: dict[str, float] = {}
    for f in p.rglob("*"):
        try:
            if f.is_file():
                current[str(f)] = f.stat().st_mtime
        except OSError:
            continue
    previous = dict(_bg_state)
    new = [k for k in current if k not in previous]
    changed = [k for k in current if k in previous and current[k] != previous[k]]
    _bg_state.clear()
    _bg_state.update(current)
    return {"ok": True, "new": new[:20], "changed": changed[:20],
            "total": len(current)}


# ── memory graph (entities from facts) ─────────────────────────────────────

_ENTITY_RE = re.compile(r"\b([A-Z][a-zA-Z0-9&.-]{2,})\b")


def memory_graph(memory, limit: int = 15) -> dict:
    """Top entities + co-occurrence pairs extracted from stored facts."""
    facts = memory.recall("", limit=500)
    counts: Counter = Counter()
    pairs: Counter = Counter()
    for f in facts:
        ents = list(dict.fromkeys(m.group(1) for m in _ENTITY_RE.finditer(f["text"])))
        counts.update(ents)
        for i in range(len(ents)):
            for j in range(i + 1, len(ents)):
                pairs[tuple(sorted((ents[i], ents[j])))] += 1
    return {"entities": [{"name": n, "count": c} for n, c in counts.most_common(limit)],
            "relations": [{"a": a, "b": b, "count": c}
                          for (a, b), c in pairs.most_common(limit)]}


def recall_today(memory) -> list[dict]:
    """Facts + audit activity from the last 24h (workspace recall)."""
    since = time.time() - 86400
    facts = [f for f in memory.recall("", limit=200) if f["created_at"] >= since]
    audit = [a for a in memory.recent_audit(limit=100) if a["created_at"] >= since]
    return facts, audit


# ── proactive + self-evolution ─────────────────────────────────────────────

def proactive_suggestions(memory) -> list[str]:
    """Read-only suggestions derived from memory/audit/watcher state."""
    out: list[str] = []
    pending = memory.pending_approvals()
    if pending:
        out.append(f"{len(pending)} approval(s) waiting — `approvals` to review.")
    now = time.time()
    stale = [f for f in memory.recall("", limit=100) if now - f["created_at"] > 30 * 86400]
    if stale:
        out.append(f"{len(stale)} fact(s) older than 30 days — "
                   "`memory about <topic>` to refresh or re-verify them.")
    due = memory.list_watchers(due_only=True)
    if due:
        out.append(f"{len(due)} watcher(s) due — `run watchers` to learn now.")
    counts: Counter = Counter()
    for a in memory.recent_audit(limit=200):
        if a["action"].startswith("cmd:"):
            counts[a["action"][4:]] += 1
    if counts:
        top, n = counts.most_common(1)[0]
        if n >= 3:
            out.append(f"You run `{top}` often ({n}×) — consider a macro: "
                       f"`macro create <name> | <steps>` (see `help`).")
    facts_today, _ = recall_today(memory)
    if facts_today:
        out.append(f"{len(facts_today)} new fact(s) learned today.")
    return out or ["All quiet, Boss. Nothing needs attention."]


def top_commands(memory, limit: int = 5) -> list[dict]:
    counts: Counter = Counter()
    for a in memory.recent_audit(limit=500):
        if a["action"].startswith("cmd:"):
            counts[a["action"][4:]] += 1
    return [{"command": c, "count": n} for c, n in counts.most_common(limit)]
