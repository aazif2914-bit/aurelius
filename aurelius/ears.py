"""Phase B — ears: offline speech recognition + wake word + meeting scribe.

Free/offline first: Windows built-in SAPI recognition (zero install) →
Vosk (if a model is downloaded) → SpeechRecognition pocketsphinx (if
installed). Push-to-talk = listen_once window; wake word = repeated
short listens checking for the keyword. Nothing is uploaded by default.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .config import DATA_DIR

WAKE_WORDS = ("aurelius", "aurellius", "hey aurelius")
MEETINGS_DIR = DATA_DIR / "meetings"
VOSK_MODEL_DIR = DATA_DIR / "vosk_model"


def contains_wake_word(text: str) -> bool:
    t = (text or "").lower()
    return any(w in t for w in WAKE_WORDS)


def _clean_reco_output(out: str) -> str:
    """Drop PowerShell warning/banner lines from recognizer stdout."""
    lines = [ln.strip() for ln in (out or "").splitlines()
             if ln.strip() and not ln.strip().upper().startswith("WARNING")]
    return " ".join(lines).strip()


def _listen_sapi(timeout_s: int, culture: str = "en-US") -> str:
    script = Path(__file__).parent / "sapi_reco.ps1"
    if not script.exists():
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy",
                            "Bypass", "-File", str(script),
                            "-TimeoutSeconds", str(timeout_s),
                            "-Culture", culture],
                           capture_output=True, text=True, timeout=timeout_s + 30)
        out = _clean_reco_output(r.stdout or "")
        return "" if out == "__NO_SPEECH__" else out
    except Exception:
        return ""


def _listen_vosk(timeout_s: int) -> str:
    """Microphone Vosk if sounddevice+vosk+model are present (optional)."""
    try:
        import json as _json

        import sounddevice as sd  # type: ignore
        import vosk  # type: ignore

        if not VOSK_MODEL_DIR.exists():
            return ""
        model = vosk.Model(str(VOSK_MODEL_DIR))
        rec = vosk.KaldiRecognizer(model, 16000)
        heard = []

        def cb(indata, frames, t, status):
            if rec.AcceptWaveform(bytes(indata)):
                res = _json.loads(rec.Result())
                if res.get("text"):
                    heard.append(res["text"])

        with sd.RawInputStream(samplerate=16000, blocksize=8000,
                               dtype="int16", channels=1, callback=cb):
            time.sleep(timeout_s)
        final = _json.loads(rec.FinalResult())
        if final.get("text"):
            heard.append(final["text"])
        return " ".join(heard)
    except Exception:
        return ""


def listen_once(timeout_s: int = 10, culture: str = "en-US") -> dict:
    """One push-to-talk window. Returns {ok, text, engine}."""
    if sys.platform == "win32":
        text = _listen_sapi(timeout_s, culture)
        if text:
            return {"ok": True, "text": text, "engine": "windows-sapi-reco"}
        return {"ok": False, "text": "", "engine": "windows-sapi-reco",
                "detail": "no speech recognized (mic muted, too quiet, or timed out)"}
    text = _listen_vosk(timeout_s)
    if text:
        return {"ok": True, "text": text, "engine": "vosk"}
    return {"ok": False, "text": "", "engine": "none",
            "detail": "no offline recognizer available (Windows SAPI, or "
                      "install vosk+sounddevice+model)"}


def wake_loop(max_cycles: int = 60, timeout_s: int = 5, culture: str = "en-US",
              on_wake=None, sleep=time.sleep) -> dict:
    """Listen cycles until the wake word is heard or cycles run out."""
    for i in range(max_cycles):
        res = listen_once(timeout_s=timeout_s, culture=culture)
        if res.get("text") and contains_wake_word(res["text"]):
            if on_wake:
                on_wake(res["text"])
            return {"woke": True, "cycles": i + 1, "heard": res["text"]}
        sleep(0.2)
    return {"woke": False, "cycles": max_cycles, "heard": ""}


def transcribe_file(path: str) -> dict:
    """Transcribe a WAV file offline (Vosk model if present, else honest error)."""
    p = Path(path).expanduser()
    if not p.is_file():
        return {"ok": False, "detail": f"no such file: {p}"}
    try:
        import json as _json
        import wave

        import vosk  # type: ignore

        if not VOSK_MODEL_DIR.exists():
            raise RuntimeError("vosk model missing")
        wf = wave.open(str(p), "rb")
        model = vosk.Model(str(VOSK_MODEL_DIR))
        rec = vosk.KaldiRecognizer(model, wf.getframerate())
        chunks = []
        while True:
            data = wf.readframes(4000)
            if not data:
                break
            if rec.AcceptWaveform(data):
                t = _json.loads(rec.Result()).get("text", "")
                if t:
                    chunks.append(t)
        t = _json.loads(rec.FinalResult()).get("text", "")
        if t:
            chunks.append(t)
        return {"ok": True, "text": " ".join(chunks), "engine": "vosk-file"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"no offline transcriber ready ({e}); "
                                       "install vosk + a model into data/vosk_model, "
                                       "or use `listen` (Windows SAPI) live"}


def scribe_meeting(memory, wav_path: str) -> dict:
    """Transcribe a meeting recording into memory + a saved transcript."""
    res = transcribe_file(wav_path)
    if not res.get("ok"):
        return res
    MEETINGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = MEETINGS_DIR / f"meeting_{stamp}.txt"
    out.write_text(res["text"], encoding="utf-8")
    for sent in re.split(r"(?<=[.!?])\s+", res["text"]):
        s = sent.strip()
        if len(s) >= 40:
            memory.remember(s, source=str(out), topic="meeting")
    memory.audit("ears", "meeting_scribed", str(out))
    return {"ok": True, "transcript": str(out), "chars": len(res["text"])}


def audio_capabilities() -> dict:
    caps = {"windows-sapi-reco": sys.platform == "win32",
            "vosk": VOSK_MODEL_DIR.exists(),
            "ffmpeg": bool(shutil.which("ffmpeg"))}
    return caps


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def looks_hindi(text: str) -> bool:
    return bool(_DEVANAGARI_RE.search(text or ""))
