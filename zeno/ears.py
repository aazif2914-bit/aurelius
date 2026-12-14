"""Phase B — ears: offline speech recognition + wake word + meeting scribe.

Free/offline first: Windows built-in SAPI recognition (zero install) →
Vosk (if a model is downloaded) → SpeechRecognition pocketsphinx (if
installed). Push-to-talk = listen_once window; wake word = repeated
short listens checking for the keyword. Nothing is uploaded by default.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import DATA_DIR
from .conversation import is_thinking, private_input, run_turn

WAKE_WORDS = ("zeno", "aurellius", "hey zeno")
MEETINGS_DIR = DATA_DIR / "meetings"
VOSK_MODEL_DIR = DATA_DIR / "vosk_model"

# Whisper often hears "Zeno" as "Zano"/"Zino"/"Hesano"; the greeting prefix
# is required for the looser variants so ordinary words do not wake Zeno.
_WAKE_RE = re.compile(
    r"\b(?:(?:hey|hi|ok|okay|yo|hello)\s+)?"
    r"(?:zeno|zino|zenoh|zeeno|xeno|zano|zenno|zen\s+o|aurel(?:l)?ius)\b", re.I)
_WAKE_FUZZY_RE = re.compile(
    r"\b(?:hey|hi|ok|okay|yo|hello)\s+"
    r"(?:hesano|hsano|seno|zena|zenah|zayno|zeyno|zeno|zano|zino)\b", re.I)


def _wake_search(text: str):
    return _WAKE_RE.search(text or "") or _WAKE_FUZZY_RE.search(text or "")


def contains_wake_word(text: str) -> bool:
    return bool(_wake_search(text))


def split_wake_word(text: str) -> tuple[bool, str]:
    """Return (woke, directive_without_the_wake_phrase)."""
    raw = (text or "").strip()
    m = _wake_search(raw)
    if not m:
        return False, raw
    rest = (raw[:m.start()] + " " + raw[m.end():]).strip(" ,.!?;:-")
    return True, " ".join(rest.split())


_WAKE_LEAD_RE = re.compile(
    r"^\s*(?:(?:hey|hi|ok|okay|yo|hello)\s+)?"
    r"(?:zeno|zino|zenoh|zeeno|xeno|zano|zenno|zen\s+o|aurel(?:l)?ius)\b[\s,:.!?]*", re.I)
_WAKE_LEAD_FUZZY_RE = re.compile(
    r"^\s*(?:hey|hi|ok|okay|yo|hello)\s+"
    r"(?:hesano|hsano|seno|zena|zenah|zayno|zeyno|zeno|zano|zino)\b[\s,:.!?]*", re.I)


def strip_leading_wake_word(text: str) -> tuple[bool, str]:
    """Strip a leading wake phrase ('Hey Zeno, ...') for typed/PTT commands."""
    raw = (text or "").strip()
    m = _WAKE_LEAD_RE.match(raw) or _WAKE_LEAD_FUZZY_RE.match(raw)
    if not m:
        return False, raw
    return True, " ".join(raw[m.end():].split())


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


def _listen_mic_whisper(timeout_s: int = 10) -> dict:
    """Push-to-talk through the companion ASR (Whisper/Vosk via sounddevice).

    Records one VAD utterance (pre-roll kept, ends on ~0.75 s silence or at
    the timeout), then transcribes offline. Returns {ok, text, engine};
    {ok: False, error: ...} on device/engine failure so callers can fall
    back to SAPI.
    """
    import collections
    import wave as _wave

    import numpy as np
    import sounddevice as sd

    speech = bytearray()
    preroll: collections.deque = collections.deque(maxlen=8)
    state = {"active": False, "silence": 0, "done": threading.Event(), "heard": False}

    def _cb(indata, _frames, _info, _status):
        global _manual_level
        if state["done"].is_set():
            return
        level = float(np.sqrt(np.mean(np.square(indata.astype(np.float32))))) / 32768.0 \
            if len(indata) else 0.0
        _manual_level = level
        chunk = indata.tobytes()
        if level > _LEVEL_THRESHOLD:
            if not state["active"]:
                speech.extend(b"".join(preroll))
                preroll.clear()
            speech.extend(chunk)
            state["active"] = True
            state["heard"] = True
            state["silence"] = 0
        elif state["active"]:
            speech.extend(chunk)
            state["silence"] += 1
            if state["silence"] >= _SILENCE_CHUNKS:
                state["done"].set()
        else:
            preroll.append(chunk)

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
                            blocksize=_STREAM_BLOCK, callback=_cb, **stream_kwargs):
            state["done"].wait(timeout=max(3, int(timeout_s)))
    except Exception as e:  # noqa: BLE001 - caller falls back to SAPI
        return {"ok": False, "text": "", "engine": _asr_engine(),
                "error": f"microphone capture failed: {str(e)[:160]}"}
    if not state["heard"] or len(speech) < _STREAM_RATE * 2 * 0.35:
        return {"ok": False, "text": "", "engine": _asr_engine(),
                "detail": "no speech recognized (mic muted, too quiet, or timed out)"}
    seg_dir = DATA_DIR / "wake_segments"
    seg_dir.mkdir(parents=True, exist_ok=True)
    path = seg_dir / f"push_{int(time.time() * 1000)}.wav"
    try:
        with _wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(_STREAM_RATE)
            wf.writeframes(bytes(speech))
        res = transcribe_file(str(path), allow_online=False)
        text = (res.get("text") or "").strip() if res.get("ok") else ""
        if text:
            return {"ok": True, "text": text, "engine": str(res.get("engine") or _asr_engine())}
        return {"ok": False, "text": "", "engine": str(res.get("engine") or _asr_engine()),
                "detail": "no speech recognized (mic muted, too quiet, or timed out)"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "text": "", "engine": _asr_engine(),
                "error": f"speech transcription failed: {str(e)[:160]}"}
    finally:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass


def listen_once(timeout_s: int = 10, culture: str = "en-US") -> dict:
    """One push-to-talk window. Returns {ok, text, engine}.

    Prefer the companion offline ASR (Whisper/Vosk over the sounddevice
    stream) when installed — far more accurate than the Windows SAPI
    recognizer; SAPI remains the zero-install fallback.
    """
    try:
        engine = _asr_engine()
    except Exception:
        engine = "none"
    if engine.startswith(("faster-whisper", "vosk")) and _streaming_available():
        try:
            res = _listen_mic_whisper(timeout_s)
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "error": str(e)[:160]}
        if res.get("ok") and res.get("text"):
            return {"ok": True, "text": res["text"], "engine": res.get("engine") or engine}
        if not res.get("error"):
            # Captured cleanly but heard nothing: do not re-listen via SAPI.
            return {"ok": False, "text": "", "engine": res.get("engine") or engine,
                    "detail": res.get("detail") or "no speech recognized (mic muted, too quiet, or timed out)"}
        # else: device/engine failure -> fall through to the fallback below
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


_manual_mic = threading.Lock()
_manual_level = 0.0
_sapi_mic = threading.Lock()


def listen_for_turn(timeout_s: int = 10) -> dict:
    """Give a manual capture priority over the background wake listener."""
    global _manual_level
    if not _manual_mic.acquire(blocking=False):
        return {"ok": False, "detail": "The microphone is already recording a turn."}
    try:
        with _sapi_mic:
            return listen_once(timeout_s=timeout_s)
    finally:
        _manual_level = 0.0
        _manual_mic.release()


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


_whisper_models: dict = {}
_whisper_lock = threading.Lock()
_ASR_NOISE = ("thank you.", "thanks for watching.", "thank you for watching.",
              "please subscribe.", "bye.", "[music]", "(music)", "[applause]",
              "...", "you")


def _clean_asr(text: str) -> str:
    t = " ".join((text or "").split()).strip()
    if t.lower() in _ASR_NOISE:
        return ""
    return t


def _whisper_model(name: str):
    """Load one Whisper model and keep it resident (tiny.en ~1 s per clip)."""
    with _whisper_lock:
        model = _whisper_models.get(name)
        if model is None:
            from faster_whisper import WhisperModel  # type: ignore

            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            model = WhisperModel(name, device="cpu", compute_type="int8",
                                 download_root=str(DATA_DIR / "whisper_models"))
            _whisper_models[name] = model
        return model


def transcribe_file(path: str, *, allow_online: bool = True) -> dict:
    """Transcribe a media file. faster-whisper (offline, ~1-2 s clips) first;
    then Vosk if a model is installed; then Google only when the optional
    speech_recognition package exists. Never uploads unless that last path is
    the only one left and the package is installed."""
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
        if not allow_online:
            return {"ok": False, "detail": f"No offline speech engine was able to transcribe this audio: {fw.get('detail') or e}"}
        try:
            import speech_recognition as sr  # type: ignore  # optional online
            r = sr.Recognizer()
            with sr.AudioFile(str(p)) as source:
                audio = r.record(source)
            text = _clean_asr(r.recognize_google(audio))
            if text:
                return {"ok": True, "text": text, "engine": "google-webspeech"}
        except Exception:
            pass
        return {"ok": False, "detail": "no speech engine ready "
                                       f"({fw.get('detail') or e}); install faster-whisper "
                                       "(pip install faster-whisper -r requirements-companion.txt) "
                                       "or use live `listen` (Windows SAPI)"}


def _faster_whisper_transcribe(path: Path) -> dict:
    try:
        from faster_whisper import WhisperModel  # type: ignore  # noqa: F401
    except Exception:
        return {"ok": False}
    try:
        from .config import companion_settings

        name = str(companion_settings().get("asr_model") or "base.en")
        model = _whisper_model(name)
        # Beam 5 + a Zeno-biased prompt/hotwords noticeably improves wake-word
        # and name accuracy over beam 1 (benchmarked on this class of laptop);
        # fall back gracefully on faster-whisper builds without hotwords.
        kwargs = dict(
            vad_filter=True, beam_size=5,
            initial_prompt="Hey Zeno. Voice commands and questions for an "
                           "assistant named Zeno, who addresses the user as Boss.",
            hotwords="Hey Zeno",
            condition_on_previous_text=False,
        )
        try:
            segments, info = model.transcribe(str(path), **kwargs)
        except TypeError:
            kwargs.pop("hotwords", None)
            segments, info = model.transcribe(str(path), **kwargs)
        text = _clean_asr(" ".join(s.text.strip() for s in segments))
        return {"ok": bool(text), "text": text,
                "engine": f"faster-whisper-{name}",
                "language": getattr(info, "language", "")}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"faster-whisper: {str(e)[:180]}"}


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
            res = listen_for_turn(timeout_s=12)
            if res.get("ok") and res.get("text"):
                turn = run_turn(brain, res["text"], "voice")
                if turn["text"]:
                    _speak_reply(brain, turn["reply"])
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


_wake_service: dict = {"thread": None, "stop": None, "brain": None, "queue": None}
_stream_state: dict = {"level": 0.0, "segments": 0, "heard": 0, "last_text": "",
                       "last_wake_at": None, "error": "", "awake_until": 0.0,
                       "last_command": "", "last_reply": "", "engine": "",
                       "followups_left": 0, "awake_deadline": 0.0, "companion_turns": 0}

_STREAM_RATE = 16000
_STREAM_BLOCK = 1024            # ~64 ms per audio callback
_LEVEL_THRESHOLD = 0.012        # normalised RMS above this counts as speech
_SILENCE_CHUNKS = 20            # ~1.3 s of silence ends an utterance (mid-sentence pauses survive)
_PREROLL_CHUNKS = 8             # keep ~0.5 s before speech so "Hey" is not clipped


def _streaming_available() -> bool:
    import importlib.util
    return (importlib.util.find_spec("sounddevice") is not None
            and importlib.util.find_spec("numpy") is not None
            and _asr_engine().startswith(("faster-whisper", "vosk")))


def _asr_engine() -> str:
    import importlib.util
    try:
        from .config import companion_settings
        model = companion_settings().get("asr_model") or "base.en"
    except Exception:
        model = "base.en"
    if importlib.util.find_spec("faster_whisper") is not None:
        return f"faster-whisper-{model}"
    if VOSK_MODEL_DIR.exists() and importlib.util.find_spec("vosk") is not None:
        return "vosk"
    if sys.platform == "win32":
        return "windows-sapi-reco"
    return "none"


def streaming_status() -> dict:
    thread = _wake_service.get("thread")
    phase = _speech_state["phase"]
    if phase == "idle":
        phase = "thinking" if is_thinking() else "listening" if _manual_mic.locked() else "idle"
    start, levels = _speech_state["meter"]
    index = max(0, int((time.monotonic() - start) / .050))
    speech_level = levels[index] if phase == "speaking" and index < len(levels) else 0.0
    return {"active": bool(thread is not None and thread.is_alive()
                            and _stream_state.get("mode") in ("streaming", "companion", "converse", "sapi-loop")),
            "level": round(_manual_level if _manual_mic.locked() else
                           float(_stream_state.get("level") or 0.0), 4),
            "phase": phase,
            "speech_level": speech_level,
            "speech_error": _speech_state["error"],
            "segments": int(_stream_state.get("segments") or 0),
            "heard": int(_stream_state.get("heard") or 0),
            "last_text": _stream_state.get("last_text") or "",
            "last_command": _stream_state.get("last_command") or "",
            "last_reply": _stream_state.get("last_reply") or "",
            "last_wake_at": _stream_state.get("last_wake_at"),
            "awake": time.time() < float(_stream_state.get("awake_until") or 0),
            "followups_left": int(_stream_state.get("followups_left") or 0),
            "companion_turns": int(_stream_state.get("companion_turns") or 0),
            "mode": _stream_state.get("mode") or "off",
            "engine": _asr_engine(),
            "error": _stream_state.get("error") or "",
            "available": _streaming_available()}


def _should_speak(brain) -> bool:
    try:
        from .config import companion_settings
        if not companion_settings().get("voice_replies", True):
            return False
    except Exception:
        pass
    return getattr(brain, "voice_on", False) is True


_reply_lock = threading.Lock()
_speech_state = {"phase": "idle", "error": "", "meter": (0.0, ())}


def _begin_playback(path) -> None:
    from .voice import playback_levels

    _speech_state["phase"] = "speaking"
    levels = playback_levels(path)
    _speech_state["meter"] = (time.monotonic(), levels)


def _speak_reply(brain, text: str) -> None:
    text = " ".join((text or "").split())
    if len(text) > 400:  # cut at a sentence boundary so speech never ends mid-word
        cut = text.rfind(". ", 0, 400)
        text = text[:cut + 1] if cut > 200 else text[:400]
    if not text or not _should_speak(brain):
        return
    with _reply_lock:
        if not _should_speak(brain):
            return
        from .voice import playback_observer, speak as _speak

        _speech_state.update(phase="preparing", error="")
        observer = playback_observer.set(_begin_playback)
        try:
            result = _speak(text, getattr(brain, "voice_profile", None))
            if not result.get("ok") or result.get("played") is False:
                _speech_state["error"] = "Spoken reply failed. Check sound output in Voice Studio."
        except Exception:
            _speech_state["error"] = "Spoken reply failed. Check sound output in Voice Studio."
        finally:
            playback_observer.reset(observer)
            _speech_state.update(phase="idle", meter=(0.0, ()))


def _followup_seconds() -> int:
    try:
        from .config import companion_settings
        return int(companion_settings().get("followup_seconds") or 12)
    except Exception:
        return 12


_MAX_FOLLOWUPS = 2            # follow-up commands accepted per wake (then sleep)
_MAX_AWAKE_SECONDS = 45       # time available for input between replies
_FILLER_WORDS = {"hey", "hi", "hello", "yo", "okay", "ok", "yeah", "yep", "yes",
                 "thanks", "thank you", "great", "cool", "nice", "perfect",
                 "bye", "goodbye", "never mind", "nevermind"}


def _close_awake_window() -> None:
    _stream_state["awake_until"] = 0.0
    _stream_state["awake_deadline"] = 0.0
    _stream_state["followups_left"] = 0
    _stream_state["waiting_for_first"] = False


def _resume_awake_window(turn_started: float, deadline: float, follow: int) -> None:
    if _stream_state["awake_deadline"] != deadline:
        return  # the listener was stopped or the window was reset during the reply
    if not _stream_state["followups_left"]:
        _close_awake_window()
        return
    ready = time.time()
    deadline += max(0.0, ready - turn_started)
    _stream_state["awake_deadline"] = deadline
    _stream_state["awake_until"] = min(ready + follow, deadline)


def _handle_utterance(brain, text: str, heard_at: float | None = None) -> None:
    """Companion turn: wake word opens a bounded hands-free window.

    Safeguards against background talk (TV, other people): at most
    _MAX_FOLLOWUPS follow-up commands, a bounded time for input,
    filler follow-ups close the window and identical repeats do not re-run. A new
    wake word always resets the window.
    """
    if _manual_mic.locked() or _speech_state["phase"] == "speaking":
        return
    woke, directive = split_wake_word(text)
    now = time.time()
    follow = _followup_seconds()
    deadline = float(_stream_state.get("awake_deadline") or 0.0)
    if deadline <= 0:
        deadline = now + _MAX_AWAKE_SECONDS
    captured = now if heard_at is None else heard_at
    awake = captured < float(_stream_state.get("awake_until") or 0) and captured < deadline
    if woke:
        _stream_state["heard"] = int(_stream_state.get("heard") or 0) + 1
        _stream_state["last_wake_at"] = now
        _stream_state["followups_left"] = _MAX_FOLLOWUPS
        _stream_state["waiting_for_first"] = not directive
        deadline = now + _MAX_AWAKE_SECONDS
        _stream_state["awake_deadline"] = deadline
        _stream_state["awake_until"] = now + follow
    else:
        if not awake or int(_stream_state.get("followups_left") or 0) <= 0:
            return
        cleaned = directive.lower().strip(" .!?,")
        if cleaned in _FILLER_WORDS:
            _close_awake_window()
            _stream_state["last_reply"] = "I’ll be here."
            _speak_reply(brain, "I’ll be here.")
            return
        if _stream_state.get("waiting_for_first"):
            _stream_state["waiting_for_first"] = False
        else:
            _stream_state["followups_left"] = int(_stream_state.get("followups_left") or 0) - 1
        _stream_state["awake_until"] = min(now + follow, deadline)
    if not directive:
        _stream_state["last_reply"] = "I’m listening."
        _speak_reply(brain, "I’m listening.")
        _resume_awake_window(now, deadline, follow)
        return
    if directive.lower().strip(" .!?,") in ("exit", "quit", "stop", "goodbye", "stand down"):
        _close_awake_window()
        _stream_state["last_reply"] = "I’ll be here."
        _speak_reply(brain, "I’ll be here.")
        return
    if not woke and directive.lower() == str(_stream_state.get("last_command") or "").lower():
        return  # echo/repeat of the previous command: do not re-run it
    _stream_state["last_command"] = "" if private_input(directive) else directive[:200]
    reply = ""
    try:
        brain._speaking = True
        reply = run_turn(brain, directive, "voice")["reply"]
    except Exception:
        reply = "Something went wrong during that request. Try again from Companion."
    finally:
        try:
            _stream_state["last_reply"] = " ".join((reply or "").split())[:300]
            _stream_state["companion_turns"] = int(_stream_state.get("companion_turns") or 0) + 1
            if not private_input(directive):
                _speak_reply(brain, reply)
        finally:
            brain._speaking = False
            _resume_awake_window(now, deadline, follow)


def _transcribe_segment(brain, pcm_bytes: bytes, heard_at: float) -> None:
    """Transcribe one VAD segment and run the companion/wake turn."""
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
        res = transcribe_file(str(path), allow_online=False)
        text = (res.get("text") or "").strip() if res.get("ok") else ""
        _stream_state["segments"] += 1
        _stream_state["engine"] = str(res.get("engine") or _stream_state.get("engine") or "")
        if not text:
            return
        if _stream_state.get("mode") == "converse":
            if text.lower() in ("exit", "quit", "stop", "goodbye"):
                return
            _stream_state["heard"] += 1
            _stream_state["turns"] = int(_stream_state.get("turns") or 0) + 1
            reply = ""
            try:
                brain._speaking = True
                reply = run_turn(brain, text, "voice")["reply"]
            except Exception:
                reply = ""
            finally:
                _speak_reply(brain, reply)
                brain._speaking = False
            return
        _handle_utterance(brain, text, heard_at)
    except Exception:
        pass
    finally:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass


def _transcribe_worker(brain, work_queue) -> None:
    while True:
        segment = work_queue.get()
        try:
            if segment is None:
                return
            _transcribe_segment(brain, *segment)
        finally:
            work_queue.task_done()


def _enqueue_segment(segment: bytes, heard_at: float) -> None:
    work = _wake_service.get("queue")
    if work is None:
        return
    try:
        work.put_nowait((segment, heard_at))
    except Exception:  # full: drop the oldest queued utterance, keep the newest
        try:
            work.get_nowait()
            work.task_done()
            work.put_nowait((segment, heard_at))
        except Exception:
            pass


def _sapi_loop(brain, stop) -> None:
    """Zero-dependency fallback: repeated short SAPI listen windows."""
    _stream_state["mode"] = "sapi-loop"
    _stream_state["engine"] = "windows-sapi-reco"
    while not stop.is_set():
        if _manual_mic.locked() or _speech_state["phase"] == "speaking":
            stop.wait(0.1)
            continue
        with _sapi_mic:
            if _manual_mic.locked() or stop.is_set():
                continue
            res = listen_once(timeout_s=5)
        if stop.is_set():
            break
        text = res.get("text") or ""
        if text:
            _stream_state["segments"] += 1
            _handle_utterance(brain, text)
        else:
            stop.wait(0.25)  # non-SAPI listen_once can return instantly; avoid a hot spin


def _stream_thread(brain, stop) -> None:
    """Continuous mic stream with RMS voice-activity segmentation.

    A short pre-roll is kept so the first syllable of "Hey Zeno" survives;
    finished utterances go through one worker so segments run in order.
    """
    import collections

    import numpy as np
    import sounddevice as sd

    if _stream_state.get("mode") not in ("converse", "companion"):
        _stream_state["mode"] = "companion"
    _stream_state["error"] = ""
    speech = bytearray()
    preroll: collections.deque = collections.deque(maxlen=_PREROLL_CHUNKS)
    silence = 0
    active = False
    heard_at = 0.0

    def _flush():
        nonlocal active, silence
        segment = bytes(speech)
        speech.clear()
        preroll.clear()
        active = False
        silence = 0
        if len(segment) > _STREAM_RATE * 2 * 0.35:
            _enqueue_segment(segment, heard_at)

    def _callback(indata, frames, _time_info, _status):
        nonlocal silence, active, heard_at
        if stop.is_set():
            return
        level = float(np.sqrt(np.mean(np.square(indata.astype(np.float32)))) / 32768.0) if len(indata) else 0.0
        _stream_state["level"] = level
        if (getattr(brain, "_speaking", False) or _manual_mic.locked()
                or _speech_state["phase"] == "speaking"):
            speech.clear()
            preroll.clear()
            active = False
            return
        chunk = indata.tobytes()
        if level > _LEVEL_THRESHOLD:
            if not active:
                heard_at = time.time()
                speech.extend(b"".join(preroll))
                preroll.clear()
            speech.extend(chunk)
            silence = 0
            active = True
            if len(speech) > _STREAM_RATE * 2 * 30:  # cap: flush noisy-room run-ons
                _flush()
        elif active:
            speech.extend(chunk)
            silence += 1
            if silence >= _SILENCE_CHUNKS:
                _flush()
        else:
            preroll.append(chunk)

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


def start_wake_service(brain, mode: str | None = None) -> dict:
    """Background wake-word listening on the system microphone.

    Streams the mic continuously with voice-activity segmentation when
    sounddevice is available (no browser speech engine involved); otherwise
    falls back to repeated Windows SAPI listen windows. "Hey Zeno" opens a
    hands-free window, the command runs through the Brain, and the reply is
    spoken when companion voice is on.
    """
    import queue
    import threading

    if _wake_service["thread"] is not None and _wake_service["thread"].is_alive():
        if mode and _stream_state.get("mode") == "converse":
            _stream_state["mode"] = mode
        return {"ok": True, "detail": "companion already listening"}
    streaming = _streaming_available()
    if not streaming and sys.platform != "win32":
        return {"ok": False, "detail": "Install the offline companion audio dependencies to enable the wake word."}
    stop = threading.Event()
    _wake_service["stop"] = stop
    _wake_service["brain"] = brain
    work_queue: queue.Queue = queue.Queue(maxsize=4)
    _wake_service["queue"] = work_queue
    threading.Thread(target=_transcribe_worker, args=(brain, work_queue),
                     daemon=True, name="zeno-wake-transcribe").start()
    target_mode = mode or ("converse" if _stream_state.get("mode") == "converse" else "companion")
    _stream_state.update({"level": 0.0, "segments": 0, "heard": 0, "last_text": "",
                          "last_wake_at": None, "error": "", "awake_until": 0.0,
                          "last_command": "", "last_reply": "",
                          "followups_left": 0, "awake_deadline": 0.0, "companion_turns": 0,
                          "waiting_for_first": False,
                          "mode": target_mode if streaming else "sapi-loop"})
    target = _stream_thread if streaming else _sapi_loop
    thread = threading.Thread(target=target, args=(brain, stop), daemon=True, name="zeno-wake-service")
    _wake_service["thread"] = thread
    thread.start()
    mode_text = "streaming microphone" if target is _stream_thread else "system microphone (SAPI loop)"
    return {"ok": True, "detail": f"companion listening on the {mode_text}"}


def start_companion(brain) -> dict:
    """Start always-listening companion ears when the config enables it."""
    try:
        from .config import companion_settings
        enabled = bool(companion_settings().get("always_listening", True))
    except Exception:
        enabled = True
    if not enabled:
        return {"ok": False, "detail": "companion listening is off in settings"}
    return start_wake_service(brain, mode="companion")


def stop_companion() -> dict:
    return stop_wake_service()


def companion_status() -> dict:
    status = wake_service_status()
    status["streaming"] = streaming_status()
    try:
        from .config import companion_settings
        status["settings"] = companion_settings()
    except Exception:
        status["settings"] = {}
    return status


def stop_wake_service() -> dict:
    stop = _wake_service.get("stop")
    if stop is not None:
        stop.set()
    work = _wake_service.get("queue")
    if work is not None:
        try:
            work.put_nowait(None)
        except Exception:
            pass
    _close_awake_window()
    thread = _wake_service.get("thread")
    if thread is not None and thread.is_alive():
        thread.join(timeout=2.0)
    return {"ok": True, "detail": "wake-word service stopping"
            if thread is not None and thread.is_alive() else "wake-word service stopped"}


def wake_service_status() -> dict:
    thread = _wake_service.get("thread")
    stop = _wake_service.get("stop")
    active = bool(thread is not None and thread.is_alive() and stop is not None and not stop.is_set())
    return {"active": active, "mode": (_stream_state.get("mode") or "off") if active else "off"}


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
        reply = run_turn(brain, text, "voice")["reply"]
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
