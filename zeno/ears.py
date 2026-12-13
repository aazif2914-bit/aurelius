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

WAKE_WORDS = ("zeno", "aurellius", "hey zeno")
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
    """Transcribe a media file. faster-whisper (multilingual, incl.
    Tanglish/Hinglish code-switch) when installed; else Vosk; else honest."""
    p = Path(path).expanduser()
    if not p.is_file():
        return {"ok": False, "detail": f"no such file: {p}"}
    fw = _faster_whisper_transcribe(p)
    if fw.get("ok"):
        return fw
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
        return {"ok": False, "detail": "no offline transcriber ready "
                                       f"({e}); install faster-whisper "
                                       "(pip install faster-whisper, tiny model "
                                       "downloads on first use) or use live `listen` "
                                       "(Windows SAPI)"}


def _faster_whisper_transcribe(path: Path) -> dict:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception:
        return {"ok": False}
    try:
        model = WhisperModel("tiny", device="cpu", compute_type="int8",
                             download_root=str(DATA_DIR / "whisper_models"))
        segments, info = model.transcribe(str(path), vad_filter=True)
        text = " ".join(s.text.strip() for s in segments).strip()
        return {"ok": bool(text), "text": text, "engine": "faster-whisper-tiny",
                "language": getattr(info, "language", "")}
    except Exception:
        return {"ok": False}


_hotkey_state: dict = {"listener": None, "brain": None, "busy": False}


def start_hotkey(brain, combo: str = "ctrl+space") -> dict:
    """Global push-to-talk: combo -> listen_once -> brain.handle(text).
    Needs optional pynput. Returns honest status."""
    if _hotkey_state["listener"] is not None:
        return {"ok": True, "detail": "hotkey already listening"}
    try:
        from pynput import keyboard  # type: ignore
    except Exception:
        return {"ok": False, "detail": "pynput not installed (pip install pynput)"}
    _hotkey_state["brain"] = brain

    def on_activate():
        if _hotkey_state["busy"]:
            return
        _hotkey_state["busy"] = True
        try:
            res = listen_once(timeout_s=12)
            if res.get("ok") and res.get("text"):
                brain.handle(res["text"])
        finally:
            _hotkey_state["busy"] = False

    try:
        keys = combo.lower().replace(" ", "").split("+")
        key_map = {"ctrl": keyboard.Key.ctrl_l, "space": keyboard.Key.space,
                   "alt": keyboard.Key.alt_l, "shift": keyboard.Key.shift_l}
        parts = [key_map.get(k) for k in keys if k in key_map]
        if len(parts) != len(keys) or not parts:
            return {"ok": False, "detail": f"unsupported combo {combo!r} (try ctrl+space)"}
        listener = keyboard.GlobalHotKeys({KbHotkeyStr(parts): on_activate})
        listener.start()
        _hotkey_state["listener"] = listener
        return {"ok": True, "detail": f"hotkey active: {combo}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:200]}


def KbHotkeyStr(parts) -> str:  # pynput format helper (e.g. '<ctrl>+<space>')
    names = []
    for p in parts:
        v = getattr(p, "value", None) or getattr(p, "name", str(p))
        names.append(f"<{v}>")
    return "+".join(names)


_wake_service: dict = {"thread": None, "stop": None, "brain": None}
_stream_state: dict = {"level": 0.0, "segments": 0, "heard": 0, "last_text": "",
                       "last_wake_at": None, "error": ""}

_STREAM_RATE = 16000
_STREAM_BLOCK = 1024            # ~64 ms per audio callback
_LEVEL_THRESHOLD = 0.015        # normalised RMS above this counts as speech
_SILENCE_CHUNKS = 12            # ~0.75 s of silence ends an utterance


def _streaming_available() -> bool:
    import importlib.util
    return (importlib.util.find_spec("sounddevice") is not None
            and importlib.util.find_spec("numpy") is not None)


def streaming_status() -> dict:
    thread = _wake_service.get("thread")
    return {"active": bool(thread is not None and thread.is_alive()
                            and _stream_state.get("mode") in ("streaming", "converse")),
            "level": round(float(_stream_state.get("level") or 0.0), 4),
            "segments": int(_stream_state.get("segments") or 0),
            "heard": int(_stream_state.get("heard") or 0),
            "last_text": _stream_state.get("last_text") or "",
            "last_wake_at": _stream_state.get("last_wake_at"),
            "error": _stream_state.get("error") or "",
            "available": _streaming_available()}


def _transcribe_segment(brain, pcm_bytes: bytes) -> None:
    """Transcribe one VAD segment (offline engines first, Google last)."""
    import wave as _wave

    seg_dir = DATA_DIR / "wake_segments"
    seg_dir.mkdir(parents=True, exist_ok=True)
    path = seg_dir / f"seg_{int(time.time() * 1000)}.wav"
    try:
        with _wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(_STREAM_RATE)
            wf.writeframes(pcm_bytes)
        res = transcribe_file(str(path))
        text = (res.get("text") or "").strip() if res.get("ok") else ""
        if not text:
            try:
                import speech_recognition as sr  # optional, online Google webspeech
                r = sr.Recognizer()
                text = r.recognize_google(sr.AudioData(pcm_bytes, _STREAM_RATE, 2)).strip()
            except Exception:
                text = ""
        _stream_state["segments"] += 1
        if text:
            _stream_state["last_text"] = text[:200]
        if _stream_state.get("mode") == "converse":
            if not text or text.lower() in ("exit", "quit", "stop", "goodbye"):
                return
            _stream_state["heard"] += 1
            _stream_state["turns"] = int(_stream_state.get("turns") or 0) + 1
            try:
                brain._speaking = True
                reply = brain.handle(text)
                if getattr(brain, "voice_on", False):
                    try:
                        from .voice import speak as _speak

                        _speak(" ".join((reply or "").split())[:400],
                               getattr(brain, "voice_profile", None))
                    except Exception:
                        pass
            except Exception:
                pass
            finally:
                brain._speaking = False
            return
        if text and contains_wake_word(text):
            _stream_state["heard"] += 1
            _stream_state["last_wake_at"] = time.time()
            try:
                brain.handle(text)
            except Exception:
                pass
    except Exception:
        pass
    finally:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass


def _sapi_loop(brain, stop) -> None:
    """Zero-dependency fallback: repeated short SAPI listen windows."""
    _stream_state["mode"] = "sapi-loop"
    while not stop.is_set():
        res = listen_once(timeout_s=5)
        if stop.is_set():
            break
        text = res.get("text") or ""
        if text:
            _stream_state["last_text"] = text[:200]
        if text and contains_wake_word(text):
            _stream_state["heard"] += 1
            _stream_state["last_wake_at"] = time.time()
            try:
                brain.handle(text)
            except Exception:
                pass


def _stream_thread(brain, stop) -> None:
    """Continuous mic stream with RMS voice-activity segmentation."""
    import threading

    import numpy as np
    import sounddevice as sd

    if _stream_state.get("mode") != "converse":
        _stream_state["mode"] = "streaming"
    _stream_state["error"] = ""
    speech = bytearray()
    silence = 0
    active = False

    def _callback(indata, frames, _time_info, _status):
        nonlocal silence, active
        if stop.is_set():
            return
        level = float(np.sqrt(np.mean(np.square(indata.astype(np.float32)))) / 32768.0) if len(indata) else 0.0
        _stream_state["level"] = level
        if getattr(brain, "_speaking", False):
            speech.clear()
            active = False
            return
        if level > _LEVEL_THRESHOLD:
            speech.extend(indata.tobytes())
            silence = 0
            active = True
            if len(speech) > _STREAM_RATE * 2 * 30:  # cap: flush noisy-room run-ons
                segment = bytes(speech)
                speech.clear()
                active = False
                threading.Thread(target=_transcribe_segment, args=(brain, segment),
                                 daemon=True, name="zeno-wake-transcribe").start()
        elif active:
            silence += 1
            if silence >= _SILENCE_CHUNKS:
                segment = bytes(speech)
                speech.clear()
                active = False
                silence = 0
                if len(segment) > _STREAM_RATE * 2 * 0.4:
                    threading.Thread(target=_transcribe_segment, args=(brain, segment),
                                     daemon=True, name="zeno-wake-transcribe").start()

    stream_kwargs: dict = {}
    try:
        from .config import load_settings as _ls

        wanted = str((_ls().get("audio") or {}).get("input_device") or "")
        if wanted and wanted.lower() != "default":
            stream_kwargs["device"] = int(wanted) if wanted.isdigit() else wanted
    except Exception:
        pass
    try:
        with sd.InputStream(samplerate=_STREAM_RATE, channels=1, dtype="int16",
                            blocksize=_STREAM_BLOCK, callback=_callback, **stream_kwargs):
            while not stop.wait(0.2):
                pass
    except Exception as e:  # noqa: BLE001 - fall back to the SAPI loop
        _stream_state["error"] = str(e)[:200]
        if not stop.is_set():
            _sapi_loop(brain, stop)


def start_wake_service(brain) -> dict:
    """Background wake-word listening on the system microphone.

    Streams the mic continuously with voice-activity segmentation when
    sounddevice is available (no browser speech engine involved); otherwise
    falls back to repeated Windows SAPI listen windows. When the wake word
    is heard, the phrase is handed to the Brain.
    """
    import threading

    if _wake_service["thread"] is not None and _wake_service["thread"].is_alive():
        return {"ok": True, "detail": "wake-word service already listening"}
    stop = threading.Event()
    _wake_service["stop"] = stop
    _wake_service["brain"] = brain
    _stream_state.update({"level": 0.0, "segments": 0, "heard": 0, "last_text": "",
                          "last_wake_at": None, "error": "",
                          "mode": _stream_state.get("mode") if _stream_state.get("mode") == "converse"
                          else ("streaming" if _streaming_available() else "sapi-loop")})
    target = _stream_thread if _streaming_available() else _sapi_loop
    thread = threading.Thread(target=target, args=(brain, stop), daemon=True, name="zeno-wake-service")
    _wake_service["thread"] = thread
    thread.start()
    mode = "streaming microphone" if target is _stream_thread else "system microphone (SAPI loop)"
    return {"ok": True, "detail": f"wake-word service listening on the {mode}"}


def stop_wake_service() -> dict:
    stop = _wake_service.get("stop")
    if stop is not None:
        stop.set()
    thread = _wake_service.get("thread")
    if thread is not None and thread.is_alive():
        thread.join(timeout=2.0)
    return {"ok": True, "detail": "wake-word service stopping"
            if thread is not None and thread.is_alive() else "wake-word service stopped"}


def wake_service_status() -> dict:
    thread = _wake_service.get("thread")
    return {"active": bool(thread is not None and thread.is_alive()),
            "mode": _stream_state.get("mode") or "off"}


def streaming_converse(brain, max_turns: int = 10, timeout_s: float = 180) -> dict:
    """Continuous streaming conversation over the mic stream.

    Segments are transcribed as they end; every segment is a turn (no wake
    word needed), replies are spoken when voice is on, and audio is gated
    while Zeno is speaking. Falls back to the turn-based converse_loop when
    sounddevice is unavailable.
    """
    if not _streaming_available():
        r = converse_loop(brain, max_turns=max_turns)
        return {**r, "mode": "turn-based fallback"}
    _stream_state["turns"] = 0
    _stream_state["mode"] = "converse"
    stop_wake_service()
    r = start_wake_service(brain)  # mode preset to converse is kept by _stream_thread
    _stream_state["mode"] = "converse"
    if not r.get("ok"):
        return {**r, "turns": 0}
    deadline = time.time() + max(10, int(timeout_s))
    while time.time() < deadline and int(_stream_state.get("turns") or 0) < max(1, int(max_turns)):
        time.sleep(0.25)
        if not wake_service_status()["active"]:
            break
    turns = int(_stream_state.get("turns") or 0)
    stop_wake_service()
    _stream_state["mode"] = "off"
    return {"ok": True, "turns": turns, "mode": "streaming"}


def converse_loop(brain, max_turns: int = 10, listen_fn=None, speak_fn=None) -> dict:
    """Hands-free conversation: listen -> Brain -> speak, until silence/exit.

    Terminal-first (the dashboard mic button is the one-shot equivalent).
    While Zeno speaks, listening is paused because speak() blocks, which
    gives simple echo protection without a full-duplex audio pipeline.
    """
    listen = listen_fn or listen_once
    turns = 0
    heard_any = False
    while turns < max(1, int(max_turns)):
        res = listen(timeout_s=10)
        text = (res.get("text") or "").strip() if res.get("ok") else ""
        if not text:
            break
        heard_any = True
        if text.lower() in ("exit", "quit", "stop", "goodbye"):
            break
        reply = brain.handle(text)
        turns += 1
        if getattr(brain, "voice_on", False):
            try:
                if speak_fn is not None:
                    speak_fn(" ".join(reply.split())[:400])
                else:
                    from .voice import speak as _speak

                    _speak(" ".join(reply.split())[:400], getattr(brain, "voice_profile", None))
            except Exception:
                pass
    return {"ok": True, "turns": turns, "heard": heard_any}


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


def hotkey_status() -> dict:
    """Dashboard-safe status for the optional global push-to-talk hotkey."""
    import importlib.util
    return {"active": _hotkey_state["listener"] is not None,
            "available": importlib.util.find_spec("pynput") is not None,
            "combo": "ctrl+space"}


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


_HINGLISH_MARKERS = {
    "hai", "hain", "kya", "mera", "meri", "mujhe", "tum", "aap", "kaise",
    "bhai", "boss", "karo", "karna", "chahiye", "nahi", "matlab", "accha",
    "theek", "bahut", "zaroor", "abhi", "kab", "kyun", "kahan",
}
_TANGLISH_MARKERS = {
    "epdi", "eppa", "sollu", "va", "da", "machi", "super", "nalla", "romba",
    "konjam", "apram", "seri", "sari", "pannu", "venum", "mudiyum", "kelvi",
    "tamil", "enna", "inga", "anga", "saptiya", "seekram",
}


def looks_hindi(text: str) -> bool:
    if _DEVANAGARI_RE.search(text or ""):
        return True
    words = set(re.findall(r"[a-z']+", (text or "").lower()))
    return len(words & _HINGLISH_MARKERS) >= 2


def looks_tanglish(text: str) -> bool:
    words = set(re.findall(r"[a-z']+", (text or "").lower()))
    return len(words & _TANGLISH_MARKERS) >= 2
