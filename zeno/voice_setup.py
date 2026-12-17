"""Voice setup: hear samples, pick manually, auto-install the chosen engine.

Setup NEVER fails hard: any download/install error falls back to the
built-in Windows SAPI voice (or espeak-ng) and prints how to retry.
Piper voice models are downloaded from upstream (rhasspy/piper-voices) at
setup time — they are not bundled or redistributed in this repo.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import requests

from .config import DATA_DIR, ROOT, hidden_subprocess_kwargs
from .voice import SAMPLE_LINE, set_default_profile, speak

PIPER_MODEL_NAME = "en_GB-alan-medium"
PIPER_MODEL_DIR = DATA_DIR / "piper_models"
PIPER_ONNX_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "en/en_GB/alan/medium/en_GB-alan-medium.onnx")
PIPER_CONFIG_URL = PIPER_ONNX_URL + ".json"

CANDIDATES = [
    {"key": "villain", "profile": "zeno_villain",
     "label": "Best sound — deep British neural + villain warp (online)"},
    {"key": "offline", "profile": "zeno_offline",
     "label": "Best offline — Piper deep male + villain warp (one-time 63 MB)"},
    {"key": "sapi", "profile": "zeno_villain_sapi",
     "label": "Instant — Windows built-in voice + villain warp (no download)"},
    {"key": "natural", "profile": "zeno_natural",
     "label": "Clean natural — same neural voice, no warp"},
]


def piper_model_path() -> Path:
    return PIPER_MODEL_DIR / f"{PIPER_MODEL_NAME}.onnx"


def _pip_install(packages: list[str], out=print) -> bool:
    if getattr(sys, "frozen", False):
        return False
    out(f"[voice setup] installing {' '.join(packages)} …")
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install",
                            "--quiet", *packages],
                           capture_output=True, text=True, timeout=900,
                           **hidden_subprocess_kwargs())
        return r.returncode == 0
    except Exception:
        return False


def _download(url: str, dest: Path, out=print) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    if chunk:
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            out(f"[voice setup] {dest.name}: {done * 100 // total}%")
        tmp.replace(dest)
        return dest.exists() and dest.stat().st_size > 0
    except Exception as e:  # noqa: BLE001 - setup must degrade, not die
        out(f"[voice setup] download failed ({e}); continuing with fallback voice.")
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def install_edge(out=print) -> bool:
    """Best-sound engine: edge-tts + miniaudio (small wheels, no ffmpeg needed)."""
    ok = _pip_install(["edge-tts>=7.0", "miniaudio"], out=out)
    if not ok:
        out("[voice setup] Edge install failed; SAPI/Piper fallback stays available.")
    return ok


def install_piper(out=print) -> bool:
    """Offline engine: piper-tts wheel + one upstream voice model download."""
    if not _pip_install(["piper-tts>=1.2"], out=out):
        return False
    model = piper_model_path()
    if not model.exists():
        if not _download(PIPER_ONNX_URL, model, out=out):
            return False
    cfg = model.with_suffix(".onnx.json")
    if not cfg.exists():
        _download(PIPER_CONFIG_URL, cfg, out=out)
    return model.exists()


def install_candidate(key: str, out=print) -> bool:
    if key == "villain" or key == "natural":
        return install_edge(out=out)
    if key == "offline":
        return install_piper(out=out)
    if key == "sapi":
        return True  # built into Windows
    return False


def _preview(candidate: dict, out=print) -> dict:
    out(f"  ▶ {candidate['label']}")
    res = speak(SAMPLE_LINE, candidate["profile"])
    out(f"    ({'played via ' + str(res.get('engine')) if res.get('ok') else 'preview unavailable'})")
    return res


def run_setup(input_fn=input, out=print, preview: bool = True) -> str:
    """Interactive picker. Returns chosen profile name (always picks something)."""
    out("\nZENO voice setup — hear a sample, then pick by number.")
    out("Free engines only. Nothing is cloned; models download from upstream.")
    for i, cand in enumerate(CANDIDATES, 1):
        out(f"  {i}. {cand['label']}")
    if preview:
        for cand in CANDIDATES:
            install_candidate(cand["key"], out=out)
            _preview(cand, out=out)
    else:
        for cand in CANDIDATES:
            install_candidate(cand["key"], out=out)
    while True:
        try:
            raw = input_fn("Pick your voice [1-4, default 1]: ").strip()
        except (EOFError, KeyboardInterrupt):
            raw = "1"
        if raw == "" or raw == "1":
            chosen = CANDIDATES[0]
            break
        if raw.isdigit() and 1 <= int(raw) <= len(CANDIDATES):
            chosen = CANDIDATES[int(raw) - 1]
            break
        out("  Please enter 1-4.")
    profile = chosen["profile"]
    if chosen["key"] == "offline":
        from .voice import save_profile_override
        save_profile_override(profile, {"piper_model": str(piper_model_path())})
    set_default_profile(profile)
    out(f"Voice set, Boss: {profile}. Change anytime with `voice setup`.")
    return profile


if __name__ == "__main__":
    run_setup()
