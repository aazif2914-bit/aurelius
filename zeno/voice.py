"""ZENO voice: free TTS engines + original DSP warp (deep commander tone).

No voice cloning, no actor samples, no copyrighted audio. Engines:
  1. Edge neural voices (free online; `pip install edge-tts miniaudio`)
  2. Piper (free offline neural; `pip install piper-tts` + a voice model)
  3. Windows SAPI (built in; zero install)
  4. espeak-ng (Linux, if present)
A profile's `engine` key picks the preferred engine; the rest are fallbacks.

Warp v2 (original pure-Python DSP): pitch-down resampling (formants drop
with pitch — the "bigger throat" menace), octave-down sub layer, subtle
feed-forward comb resonance, soft-knee saturation on peaks only, gentle
low-pass. Pitch is floored at 0.75 — below that speech turns cartoonish.
"""
from __future__ import annotations

import asyncio
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
from contextvars import ContextVar
from pathlib import Path
from typing import Callable

from .config import CONFIG_DIR, DATA_DIR, ROOT, load_settings

TARGET_SR = 22050
PITCH_FLOOR = 0.75
DEFAULT_PROFILE = "zeno_natural"
_BUILTIN_PROFILES = {
    "zeno_villain": {"edge_voice": "en-GB-RyanNeural", "engine": "edge",
                         "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                         "pitch": 0.78, "intensity": 0.65, "rate": -1,
                         "edge_rate": "-8%"},
    "zeno_villain_sapi": {"edge_voice": "en-GB-RyanNeural", "engine": "sapi",
                              "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                              "pitch": 0.78, "intensity": 0.6, "rate": -2},
    "zeno_offline": {"edge_voice": "en-GB-RyanNeural", "engine": "piper",
                         "sapi_voice": "Microsoft David Desktop",
                         "piper_model": "data/piper_models/en_GB-alan-medium.onnx",
                         "pitch": 0.80, "intensity": 0.55, "rate": -1},
    "zeno_prime": {"edge_voice": "en-GB-RyanNeural", "engine": "edge",
                       "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                       "pitch": 0.86, "intensity": 0.7, "rate": -1},
    "zeno_hindi": {"edge_voice": "hi-IN-MadhurNeural", "engine": "edge",
                       "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                       "pitch": 0.85, "intensity": 0.5, "rate": 0},
    "zeno_alert": {"edge_voice": "en-GB-RyanNeural", "engine": "edge",
                       "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                       "pitch": 0.88, "intensity": 0.45, "rate": 1,
                       "edge_rate": "+6%"},
    "zeno_whisper": {"edge_voice": "en-GB-RyanNeural", "engine": "edge",
                         "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                         "pitch": 0.9, "intensity": 0.3, "rate": -4,
                         "edge_rate": "-15%"},
    "zeno_cold": {"edge_voice": "en-GB-ThomasNeural", "engine": "edge",
                      "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                      "pitch": 0.80, "intensity": 0.9, "rate": -2},
    "zeno_brief": {"edge_voice": "en-US-GuyNeural", "engine": "edge",
                       "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                       "pitch": 0.92, "intensity": 0.45, "rate": 0},
    "zeno_natural": {"edge_voice": "en-GB-RyanNeural", "engine": "edge",
                         "sapi_voice": "Microsoft David Desktop", "piper_model": "",
                         "pitch": 1.0, "intensity": 0.0, "rate": 0},
}
SAMPLE_LINE = "I’m here. Say what’s on your mind, and we’ll take it from there."


# ── profiles ───────────────────────────────────────────────────────────────

def load_profiles() -> dict:
    profiles = {k: dict(v) for k, v in _BUILTIN_PROFILES.items()}
    for path in (CONFIG_DIR / "voices.example.json", CONFIG_DIR / "voices.json"):
        try:
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                for name, prof in (data or {}).items():
                    merged = dict(profiles.get(name, {}))
                    merged.update(prof or {})
                    profiles[name] = merged
        except Exception:
            continue
    return profiles


def _normalize_profile_name(name: str) -> str:
    """Map pre-rename profile ids (aurelius_*) onto current zeno_* ids."""
    n = (name or "").lower().strip()
    if n.startswith("aurelius_"):
        n = "zeno_" + n[len("aurelius_"):]
    return n


def get_profile(name: str | None = None) -> tuple[str, dict]:
    profiles = load_profiles()
    name = _normalize_profile_name(name or DEFAULT_PROFILE)
    if name not in profiles:
        name = DEFAULT_PROFILE
    return name, profiles[name]


def _read_voice_state() -> dict:
    try:
        return json.loads((CONFIG_DIR / "voice_state.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def set_default_profile(name: str) -> bool:
    name = _normalize_profile_name(name or "")
    if name not in load_profiles():
        return False
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    state = _read_voice_state()
    state["profile"] = name
    state["chosen"] = True
    (CONFIG_DIR / "voice_state.json").write_text(json.dumps(state), encoding="utf-8")
    return True


def voice_chosen() -> bool:
    return bool(_read_voice_state().get("chosen"))


def current_profile() -> str:
    name = _normalize_profile_name(str(_read_voice_state().get("profile") or DEFAULT_PROFILE))
    return name if name in load_profiles() else DEFAULT_PROFILE


def save_profile_override(name: str, overrides: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    path = CONFIG_DIR / "voices.json"
    data = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        data = {}
    data.setdefault(name, {}).update(overrides)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ── engine availability ────────────────────────────────────────────────────

def _has_edge_tts() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except Exception:
        return False


def _has_miniaudio() -> bool:
    try:
        import miniaudio  # noqa: F401
        return True
    except Exception:
        return False


def _has_piper() -> bool:
    if shutil.which("piper"):
        return True
    try:
        import piper  # noqa: F401
        return True
    except Exception:
        return False


def available_engines() -> dict:
    return {
        "edge-neural": _has_edge_tts() and (_has_miniaudio() or bool(shutil.which("ffmpeg"))),
        "piper": _has_piper(),
        "windows-sapi": sys.platform == "win32",
        "espeak-ng": bool(shutil.which("espeak-ng")),
    }


def sapi_voices() -> list[str]:
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Add-Type -AssemblyName System.Speech; "
             "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
             "$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }"],
            capture_output=True, text=True, timeout=30)
        return [ln.strip() for ln in (out.stdout or "").splitlines() if ln.strip()]
    except Exception:
        return []


def voice_collection_report() -> str:
    profiles = load_profiles()
    engines = available_engines()
    lines = ["VOICE COLLECTION (ZENO originals — free engines + DSP warp):"]
    cur = current_profile()
    for name, p in profiles.items():
        lines.append(
            f"• {name}{'  ← ACTIVE' if name == cur else ''}: "
            f"engine={p.get('engine')} edge={p.get('edge_voice')} "
            f"pitch={p.get('pitch')} warp={p.get('intensity')}")
    lines.append("Engines: " + ", ".join(
        f"{k}={'ready' if v else 'unavailable'}" for k, v in engines.items()))
    sv = sapi_voices()
    if sv:
        lines.append("Windows voices: " + ", ".join(sv))
    lines.append("Commands: voice test | voice say <text> | voice set <profile> | voice setup | voice on/off")
    return "\n".join(lines)


# ── WAV IO + DSP warp v2 (stdlib only, original implementation) ───────────

def read_wav_mono(path: Path) -> tuple[list[float], int]:
    with wave.open(str(path), "rb") as w:
        nch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        raise ValueError(f"expected 16-bit wav, got sampwidth={sw}")
    vals = struct.unpack("<" + "h" * (len(raw) // 2), raw)
    if nch > 1:
        mono = [sum(vals[i:i + nch]) / nch for i in range(0, len(vals), nch)]
    else:
        mono = [float(v) for v in vals]
    return [v / 32768.0 for v in mono], sr


def write_wav_mono(path: Path, samples: list[float], sr: int = TARGET_SR) -> None:
    frames = b"".join(
        struct.pack("<h", max(-32767, min(32767, int(s * 32767)))) for s in samples)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(frames)


def _resample(samples: list[float], factor: float) -> list[float]:
    """Linear-interp resample: factor<1 lowers pitch (and slows)."""
    if factor == 1.0 or not samples:
        return list(samples)
    out_len = max(1, int(len(samples) / factor))
    out = []
    last = len(samples) - 1
    for i in range(out_len):
        pos = i * factor
        j = int(pos)
        frac = pos - j
        a = samples[j]
        b = samples[j + 1] if j + 1 <= last else a
        out.append(a + (b - a) * frac)
    return out


def warp_samples(samples: list[float], sr: int, pitch: float = 0.78,
                 intensity: float = 0.65) -> list[float]:
    """Villain warp: deep pitch + sub weight + subtle comb + peak saturation."""
    pitch = max(PITCH_FLOOR, min(1.5, pitch))  # floor: below 0.75 = cartoon
    x = _resample(samples, pitch)
    if intensity <= 0:
        return x
    inten = max(0.0, min(1.0, intensity))
    n = len(x)
    # Octave-down sub layer (lowpassed half-rate copy), mixed underneath.
    sub = _resample(x, 0.5)
    sub_g = 0.38 * inten
    mixed = []
    lp = 0.0
    for i in range(n):
        s = sub[i] if i < len(sub) else 0.0
        lp += 0.18 * (s - lp)
        mixed.append(x[i] + sub_g * lp)
    # Feed-forward comb resonance — subtle shell (felt, not heard as effect).
    d1 = max(1, int(0.0085 * sr))
    d2 = max(1, int(0.0132 * sr))
    g1, g2 = 0.35 * inten, -0.22 * inten
    comb = []
    for i in range(n):
        v = mixed[i]
        if i - d1 >= 0:
            v += g1 * mixed[i - d1]
        if i - d2 >= 0:
            v += g2 * mixed[i - d2]
        comb.append(v)
    # Soft-knee saturation: dry below the knee, tanh grit only on peaks.
    knee = 0.45
    drive = 1.0 + 1.6 * inten
    norm = math.tanh(drive * knee) / knee if knee else 1.0
    out = []
    lp2 = 0.0
    for i in range(n):
        v = comb[i]
        excess = max(0.0, min(1.0, (abs(v) - knee) / 0.55)) * inten
        sat = math.tanh(drive * v) / (norm * drive) if norm else v
        wet = (1.0 - excess) * v + excess * sat
        lp2 += (0.45 + 0.3 * inten) * (wet - lp2)  # darkens highs = menace
        out.append((1.0 - inten * 0.55) * x[i] + (inten * 0.55) * lp2)
    peak = max((abs(v) for v in out), default=0.0) or 1.0
    gain = 0.89 / peak
    fade = min(int(0.005 * sr), max(1, n // 20))
    for i in range(n):
        g = gain
        if i < fade:
            g *= i / fade
        elif i >= n - fade:
            g *= (n - 1 - i) / fade
        out[i] *= g
    return out


def warp_wav(src: Path, dst: Path, pitch: float, intensity: float) -> None:
    samples, sr = read_wav_mono(src)
    if sr != TARGET_SR:
        samples = _resample(samples, sr / TARGET_SR)
        sr = TARGET_SR
    write_wav_mono(dst, warp_samples(samples, sr, pitch, intensity), sr)


def estimate_pitch_hz(samples: list[float], sr: int) -> float:
    """Crude zero-crossing pitch estimate (accurate on tones, rough on speech)."""
    if not samples:
        return 0.0
    win = min(len(samples), sr // 2)
    start = max(0, (len(samples) - win) // 2)
    seg = samples[start:start + win]
    crossings = sum(1 for i in range(1, len(seg)) if (seg[i - 1] < 0) != (seg[i] < 0))
    return crossings / 2.0 * sr / max(1, len(seg))


# ── synthesis engines (each writes a wav; Edge decodes via miniaudio/ffmpeg) ─

# Chosen per reply; voice previews and manual speech keep the selected profile.
spoken_delivery: ContextVar[str] = ContextVar("spoken_delivery", default="natural")
_DELIVERY = {
    "gentle": (-1, "-7%", "-4Hz", "lower"),
    "bright": (1, "+5%", "+8Hz", "higher"),
}


def _synth_sapi(text: str, profile: dict, out_wav: Path) -> bool:
    if sys.platform != "win32":
        return False
    script = Path(__file__).parent / "sapi_synth.ps1"
    if not script.exists():
        return False
    rate_delta, _, _, pitch = _DELIVERY.get(spoken_delivery.get(), (0, "", "", "normal"))
    rate = max(-10, min(10, int(profile.get("rate", -1)) + rate_delta))
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as tf:
        tf.write(text)
        text_file = tf.name
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script), "-TextFile", text_file,
             "-OutFile", str(out_wav),
             "-VoiceName", str(profile.get("sapi_voice") or ""),
             "-Rate", str(rate), "-Pitch", pitch],
            capture_output=True, text=True, timeout=8)
        return r.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000
    except Exception:
        return False
    finally:
        try:
            Path(text_file).unlink()
        except OSError:
            pass


def _mp3_to_wav_samples(mp3_path: Path) -> list[float] | None:
    """Decode mp3 to mono TARGET_SR samples (miniaudio preferred, ffmpeg fallback)."""
    if _has_miniaudio():
        try:
            import miniaudio
            decoded = miniaudio.decode_file(
                str(mp3_path), output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=1, sample_rate=TARGET_SR)
            raw = decoded.samples
            vals = struct.unpack("<" + "h" * (len(raw) // 2), raw)
            return [v / 32768.0 for v in vals]
        except Exception:
            pass
    if shutil.which("ffmpeg"):
        tmp = mp3_path.with_suffix(".ff.wav")
        r = subprocess.run(["ffmpeg", "-y", "-i", str(mp3_path),
                            "-ar", str(TARGET_SR), "-ac", "1", str(tmp)],
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and tmp.exists():
            samples, _ = read_wav_mono(tmp)
            tmp.unlink(missing_ok=True)
            return samples
    return None


def _synth_edge(text: str, profile: dict, out_wav: Path) -> bool:
    if not _has_edge_tts():
        return False
    try:
        import edge_tts

        async def _run():
            kwargs = {}
            _, rate, pitch, _ = _DELIVERY.get(spoken_delivery.get(), (0, "", "", ""))
            if rate or profile.get("edge_rate"):
                kwargs["rate"] = rate or str(profile["edge_rate"])
            if pitch:
                kwargs["pitch"] = pitch
            await edge_tts.Communicate(
                text, str(profile.get("edge_voice") or "en-GB-RyanNeural"),
                **kwargs).save(str(out_wav) + ".mp3")

        asyncio.run(asyncio.wait_for(_run(), timeout=5))
        mp3 = Path(str(out_wav) + ".mp3")
        samples = _mp3_to_wav_samples(mp3)
        mp3.unlink(missing_ok=True)
        if samples is None:
            return False
        write_wav_mono(out_wav, samples, TARGET_SR)
        return out_wav.exists()
    except Exception:
        return False


def _resolve_model_path(model: str) -> Path:
    p = Path(model)
    return p if p.is_absolute() else ROOT / p


def _synth_piper(text: str, profile: dict, out_wav: Path) -> bool:
    model = str(profile.get("piper_model") or "")
    if not model:
        return False
    model_path = _resolve_model_path(model)
    if not model_path.exists():
        return False
    cmds = []
    exe = shutil.which("piper")
    if exe:
        cmds.append([exe])
    cmds.append([sys.executable, "-m", "piper"])
    for base in cmds:
        try:
            r = subprocess.run(base + ["--model", str(model_path),
                                       "--output_file", str(out_wav)],
                               input=text.encode("utf-8"), capture_output=True,
                               timeout=10)
            if r.returncode == 0 and out_wav.exists():
                return True
        except Exception:
            continue
    return False


def _synth_espeak(text: str, profile: dict, out_wav: Path) -> bool:
    if not shutil.which("espeak-ng"):
        return False
    r = subprocess.run(["espeak-ng", "-w", str(out_wav), text],
                       capture_output=True, timeout=6)
    return r.returncode == 0 and out_wav.exists()


_ENGINE_FUNCS = {
    "edge": ("edge-neural", _synth_edge),
    "piper": ("piper", _synth_piper),
    "sapi": ("windows-sapi", _synth_sapi),
    "espeak": ("espeak-ng", _synth_espeak),
}
_ENGINE_ORDER = ["edge", "piper", "sapi", "espeak"]


def _ordered_engines(profile: dict) -> list[tuple[str, object]]:
    order = list(_ENGINE_ORDER)
    pref = str(profile.get("engine") or "").lower()
    if pref in order:
        order.remove(pref)
        order.insert(0, pref)
    return [_ENGINE_FUNCS[k] for k in order]


# ── playback ───────────────────────────────────────────────────────────────

playback_observer: ContextVar[Callable[[Path], None] | None] = ContextVar(
    "playback_observer", default=None)


def playback_levels(path: Path, frame_seconds: float = .050) -> tuple[float, ...]:
    """Read a short RMS envelope from Zeno's 16-bit output WAV."""
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            return ()
        count = max(1, int(wav.getframerate() * frame_seconds))
        levels = []
        for _ in range(2400):
            frame = wav.readframes(count)
            if not frame:
                break
            samples = struct.unpack(f"<{len(frame) // 2}h", frame)
            power = sum(sample * sample for sample in samples) / len(samples)
            levels.append(round(math.sqrt(power) / 32768, 4))
        return tuple(levels)


_playback_epoch = 0


def stop_playback():
    global _playback_epoch
    _playback_epoch += 1
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(None, 0)


def playback_epoch():
    return _playback_epoch


def play_wav(path: Path) -> bool:
    epoch = _playback_epoch
    def report_start():
        observe = playback_observer.get()
        if observe:
            try:
                observe(path)
            except (ValueError, OSError, wave.Error, EOFError):
                pass  # Metering can never interrupt playback.

    try:
        device = str((load_settings().get("audio") or {}).get("output_device") or "")
        if device and device.lower() != "default":
            import sounddevice as sd

            with wave.open(str(path), "rb") as audio:
                with sd.RawOutputStream(device=device, samplerate=audio.getframerate(),
                                        channels=audio.getnchannels(), dtype="int16") as output:
                    samples = audio.readframes(audio.getnframes())
                    report_start()
                    block = max(2, audio.getframerate() // 20 * audio.getnchannels() * 2)
                    for offset in range(0, len(samples), block):
                        if epoch != _playback_epoch:
                            output.abort()
                            break
                        output.write(samples[offset:offset + block])
            return True
        if sys.platform == "win32":
            import winsound
            report_start()
            with wave.open(str(path), "rb") as sound:
                duration = sound.getnframes() / sound.getframerate()
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
            until = time.monotonic() + duration
            while epoch == _playback_epoch and time.monotonic() < until:
                time.sleep(.025)
            if epoch != _playback_epoch:
                winsound.PlaySound(None, 0)
            return True
        for player in ("ffplay", "afplay", "paplay", "aplay"):
            exe = shutil.which(player)
            if exe:
                args = [exe, str(path)] if player != "ffplay" else [exe, "-nodisp", "-autoexit", str(path)]
                report_start()
                return subprocess.run(args, capture_output=True, timeout=120).returncode == 0
    except Exception:
        return False
    return False


# ── top level ──────────────────────────────────────────────────────────────

def synthesize(text: str, profile_name: str | None = None,
               out_wav: Path | None = None) -> dict:
    """Synthesize + warp. Returns {ok, engine, profile, wav, seconds}."""
    name, profile = get_profile(profile_name or current_profile())
    if sys.platform == "win32" and name == DEFAULT_PROFILE:
        profile = {**profile, "engine": "sapi"}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_wav = out_wav or (DATA_DIR / "voice_out.wav")
    with tempfile.TemporaryDirectory(prefix="zeno-synth-") as folder:
        raw = Path(folder) / "raw.wav"
        from .config import interaction_settings
        local = interaction_settings().get("local_only")
        for eng_name, fn in _ordered_engines(profile):
            if local and eng_name == "edge-neural":
                continue
            try:
                if fn(text, profile, raw):
                    t0 = time.time()
                    warp_wav(raw, out_wav, float(profile.get("pitch", 0.78)),
                             float(profile.get("intensity", 0.65)))
                    secs = (out_wav.stat().st_size / (TARGET_SR * 2)) if out_wav.exists() else 0
                    return {"ok": True, "engine": eng_name, "profile": name,
                            "wav": str(out_wav), "seconds": round(float(secs), 2),
                            "took_s": round(time.time() - t0, 2)}
            except Exception:
                continue
    return {"ok": False, "engine": "", "profile": name, "wav": "", "seconds": 0}


def clean_for_speech(text: str) -> str:
    """Strip markdown/symbols so TTS never reads '*', '-', '##' or URLs aloud."""
    t = text or ""
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://\S+", "link", t)
    t = re.sub(r"www\.\S+", "link", t)
    t = t.replace("```", " ").replace("`", " ")
    t = t.replace("**", "").replace("__", " ")
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*>\s?", "", t)
    t = re.sub(r"(?m)^\s*[-*•]\s+", "", t)
    t = re.sub(r"(?m)^\s*\d+[.)]\s+", "", t)
    t = t.replace("&", " and ")
    for ch in "*#|~^[]{}()<>":
        t = t.replace(ch, " ")
    t = t.replace("_", " ")
    t = t.replace("—", ", ").replace("–", ", ")
    t = re.sub(r"\s+-\s+", ", ", t)
    t = re.sub(r",\s*,+", ", ", t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+([,.!?])", r"\1", t)
    return t.strip()


def speak(text: str, profile_name: str | None = None, play: bool = True) -> dict:
    text = " ".join(clean_for_speech(text).split()).strip()
    if not text:
        return {"ok": False, "engine": "", "profile": current_profile(), "wav": "", "seconds": 0}
    if len(text) > 900:
        text = text[:900]
    # Hindi auto-routing: Devanagari text speaks with the Hindi profile
    # unless the Boss explicitly picked a voice for this utterance.
    if profile_name is None:
        from .ears import looks_hindi

        cur = current_profile()
        if cur in ("zeno_villain", "zeno_prime", "zeno_natural") \
                and looks_hindi(text):
            profile_name = "zeno_hindi"
    if not play:  # Tests and callers requesting a reusable WAV can keep it.
        return synthesize(text, profile_name)
    epoch = _playback_epoch
    with tempfile.TemporaryDirectory(prefix="zeno-play-") as folder:
        res = synthesize(text, profile_name, out_wav=Path(folder) / "reply.wav")
        if res["ok"]:
            res["played"] = epoch == _playback_epoch and play_wav(Path(res["wav"]))
            res["wav"] = ""
        return res
