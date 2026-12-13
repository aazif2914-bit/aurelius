"""Lightweight localhost dashboard; UI sources live in ui/ without a build step."""
from __future__ import annotations

import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .brief import build_briefing
from .config import ASSET_ROOT, PROVIDER_NAMES, custom_endpoint, key_status, set_custom_endpoint, set_key
from .keys_hub import test_keys

UI_DIR = Path(__file__).resolve().parent / "ui"
PAGE = (UI_DIR / "index.html").read_text(encoding="utf-8").replace(
    "__ZENO_STYLE__", (UI_DIR / "style.css").read_text(encoding="utf-8")
    + "\n" + (UI_DIR / "console.css").read_text(encoding="utf-8")
).replace("__ZENO_SCRIPT__", (UI_DIR / "app.js").read_text(encoding="utf-8"))

# Exact allowlist: never expose config, state, or arbitrary filesystem paths.
ASSETS = {
    "/assets/logo.png": ("logo.png", "image/png"),
    "/assets/mark.svg": ("mark.svg", "image/svg+xml"),
    "/assets/core.svg": ("core.svg", "image/svg+xml"),
    "/assets/fonts/dm-sans.woff2": ("fonts/dm-sans.woff2", "font/woff2"),
    "/assets/fonts/newsreader.woff2": ("fonts/newsreader.woff2", "font/woff2"),
    "/assets/fonts/chakra-petch.woff2": ("fonts/chakra-petch.woff2", "font/woff2"),
    "/assets/fonts/ibm-plex-mono.woff2": ("fonts/ibm-plex-mono.woff2", "font/woff2"),
}


def _revenue() -> list:
    try:
        from .commerce2 import revenue_series
        return revenue_series(days=14)
    except Exception:
        return []


def make_handler(brain):
    # Per-launch token: the served page carries it, mutating API calls must
    # present it. Other local processes cannot drive approvals/mic/etc.
    _token = secrets.token_hex(16)
    _page = PAGE.replace("__ZENO_TOKEN__", _token)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send(self, body, code=200, ctype="application/json"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, body, code=200):
            return self._send(json.dumps(body), code)

        def do_GET(self):
            try:
                return self._get()
            except (BrokenPipeError, ConnectionError):
                pass  # The browser closed or cancelled a request.
            except Exception:
                try:
                    return self._json({"error": "This view could not load. Check the local service and try again."}, 500)
                except (BrokenPipeError, ConnectionError):
                    pass

        def _get(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self._send(_page, ctype="text/html; charset=utf-8")
            if u.path in ASSETS:
                filename, mime = ASSETS[u.path]
                asset = ASSET_ROOT / "assets" / filename
                if asset.is_file():
                    return self._send(asset.read_bytes(), ctype=mime)
                return self._json({"error": "Asset not found"}, 404)
            if u.path == "/favicon.ico":
                return self._send(b"", 204, "image/x-icon")
            m = brain.memory
            if u.path == "/api/status":
                return self._json({"facts": m.fact_count(), "knowledge": m.knowledge_count(),
                                   "pending_approvals": len(m.pending_approvals()), "watchers": m.list_watchers()})
            if u.path == "/api/keys":
                ep = custom_endpoint()
                return self._json({"status": key_status(), "providers": list(PROVIDER_NAMES),
                                   "custom": {"base_url": ep["base_url"], "model": ep["model"]}})
            if u.path == "/api/approvals":
                return self._json({"approvals": m.pending_approvals()})
            if u.path == "/api/briefing":
                return self._json({"text": build_briefing(m)})
            if u.path == "/api/memory":
                return self._json({"facts": m.recall(parse_qs(u.query).get("q", [""])[0], limit=30)})
            if u.path == "/api/keys/test":
                ok, report = test_keys()
                # A failed provider check is a completed report, not a transport error.
                return self._json({"ok": ok, "report": report})
            if u.path == "/api/privacy":
                return self._json({"facts": m.facts_by_source()})
            if u.path == "/api/audit":
                return self._json({"audit": m.recent_audit(limit=30)})
            if u.path == "/api/system":
                from .workstation import system_status
                # The dashboard needs memory/disk, not the slow Windows battery probe.
                return self._json({"system": system_status(include_battery=False)})
            if u.path == "/api/insights":
                from .perception import memory_graph, proactive_suggestions
                from .workstation import system_status
                try:
                    graph = memory_graph(m, limit=8)
                except Exception:
                    graph = {"entities": []}
                return self._json({"system": system_status(), "pending_approvals": len(m.pending_approvals()),
                                   "proactive": proactive_suggestions(m), "revenue_series": _revenue(),
                                   "entities": graph.get("entities", [])})
            if u.path == "/api/autostart":
                from .autostart import status
                return self._json(status())
            if u.path == "/api/voice":
                from .voice import available_engines, current_profile, load_profiles
                return self._json({"profiles": list(load_profiles()), "current": current_profile(),
                                   "engines": ", ".join(f"{k}={'ready' if v else 'off'}" for k, v in available_engines().items())})
            if u.path == "/api/agents":
                from .orchestrator import agent_status
                return self._json(agent_status(m))
            if u.path == "/api/devices":
                from .smarthome import home_status, list_entities, tuya_devices
                try:
                    home = list_entities()
                except Exception as e:  # noqa: BLE001
                    home = {"ok": False, "detail": str(e)[:200]}
                phone_devices = []
                try:
                    from .phone import devices as _phone_devices

                    phone_devices = _phone_devices()
                except Exception:
                    phone_devices = []
                from .broker import broker_status
                from .discord_bot import discord_status
                from .spotify import spotify_status
                return self._json({
                    "smart_home": {"status": home_status(), "entities": home.get("entities") or [],
                                   "detail": home.get("detail") if not home.get("ok") else ""},
                    "tuya": {"devices": tuya_devices()},
                    "phone": {"devices": phone_devices},
                    "spotify": spotify_status(),
                    "discord": discord_status(),
                    "broker": broker_status(),
                })
            if u.path == "/api/services/status":
                from .broker import broker_status
                from .discord_bot import discord_status
                from .gmail import gmail_status
                from .smarthome import home_status
                from .spotify import spotify_status
                return self._json({
                    "spotify": spotify_status(), "smart_home": home_status(),
                    "gmail": gmail_status(), "broker": broker_status(),
                    "discord": discord_status(),
                })
            if u.path == "/api/audio/devices":
                try:
                    import sounddevice as sd

                    devices = sd.query_devices()
                    inputs = [d["name"] for d in devices if d.get("max_input_channels", 0) > 0]
                    outputs = [d["name"] for d in devices if d.get("max_output_channels", 0) > 0]
                    return self._json({"ok": True, "inputs": ["Default"] + inputs,
                                       "outputs": ["Default"] + outputs})
                except Exception as e:  # noqa: BLE001
                    return self._json({"ok": False, "inputs": [], "outputs": [], "detail": str(e)[:200]})
            if u.path == "/api/circuit":
                from .circuit import advise

                return self._json(advise(parse_qs(u.query).get("q", [""])[0]))
            if u.path == "/api/autonomy":
                from .config import get_autonomy
                return self._json({"autonomy": get_autonomy()})
            if u.path == "/api/wake/status":
                from .ears import streaming_status, wake_service_status
                return self._json({**wake_service_status(), "streaming": streaming_status()})
            if u.path == "/api/companion":
                from .companion import status

                return self._json(status())
            if u.path == "/api/models":
                from .config import load_settings
                from .providers.opencode_service import list_models

                cfg = load_settings()
                models = list_models()
                current = str(cfg.get("default_model") or "")
                if current and "/" not in current and f"opencode/{current}" in models:
                    current = f"opencode/{current}"
                if current and current not in models:
                    models.insert(0, current)
                return self._json({"ok": True, "current": current, "models": models,
                                   "source": "opencode-desktop" if models else "fallback",
                                   "fallback": list(cfg.get("free_models") or [])})
            if u.path == "/api/mic/level":
                from .ears import streaming_status
                return self._json(streaming_status())
            if u.path == "/api/mic/status":
                from .ears import audio_capabilities, hotkey_status
                caps = audio_capabilities()
                engine = ("windows-sapi-reco" if caps.get("windows-sapi-reco")
                          else "vosk" if caps.get("vosk") else "none")
                return self._json({"backend_listen": engine != "none", "engine": engine,
                                   "capabilities": caps, "hotkey": hotkey_status()})
            if u.path == "/api/screen/status":
                from .screen import watch_status

                return self._json(watch_status())
            return self._json({"error": "Not found"}, 404)

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length < 0 or length > 1_048_576:
                    return self._json({"error": "Request body is too large."}, 413)
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    return self._json({"error": "Expected a JSON object."}, 400)
                if self.headers.get("X-Zeno-Token") != _token:
                    return self._json({"error": "Missing or invalid dashboard token. Reload the page."}, 401)
                return self._post(urlparse(self.path).path, body)
            except (ValueError, TypeError):
                return self._json({"error": "Invalid request. Check the supplied values."}, 400)
            except (BrokenPipeError, ConnectionError):
                pass
            except Exception:
                try:
                    return self._json({"error": "The action could not complete. Review the activity log before retrying."}, 500)
                except (BrokenPipeError, ConnectionError):
                    pass

        def _post(self, path, body):
            if path == "/api/keys":
                provider = str(body.get("provider") or "")
                key = str(body.get("key") or "")
                is_custom = provider.lower().strip() == "custom"
                custom = None
                if is_custom and ("base_url" in body or "model" in body):
                    try:
                        custom = set_custom_endpoint(str(body.get("base_url") or ""),
                                                     str(body.get("model") or ""))
                    except ValueError as e:
                        return self._json({"error": str(e)}, 400)
                if is_custom and not key.strip():
                    pass  # editing URL/model only: keep the saved key
                else:
                    try:
                        set_key(provider, key)
                    except ValueError as e:
                        return self._json({"error": str(e)}, 400)
                if custom is None:
                    ep = custom_endpoint()
                    custom = {"base_url": ep["base_url"], "model": ep["model"]}
                return self._json({"status": key_status(), "custom": custom})
            if path == "/api/chat":
                reply = brain.handle(str(body.get("text") or ""))
                try:
                    from .config import companion_settings

                    if getattr(brain, "voice_on", False) is True \
                            and companion_settings().get("voice_replies", True):
                        import threading

                        from .voice import speak as _speak

                        threading.Thread(
                            target=_speak,
                            args=(" ".join((reply or "").split())[:400],
                                  getattr(brain, "voice_profile", None)),
                            daemon=True, name="zeno-chat-voice").start()
                except Exception:
                    pass
                return self._json({"reply": reply})
            if path == "/api/listen":
                # System-microphone push-to-talk (Windows SAPI, or Vosk when a
                # model is installed). Heard speech runs through the Brain only
                # when the operator explicitly asks to execute it.
                from .ears import listen_once
                execute = body.get("execute", True)
                if not isinstance(execute, bool):
                    return self._json({"error": "Execute must be true or false."}, 400)
                timeout_s = max(3, min(20, int(body.get("timeout_s") or 10)))
                result = listen_once(timeout_s=timeout_s)
                if not result.get("ok") or not (result.get("text") or "").strip():
                    return self._json({"error": result.get("detail") or "No speech recognized. Check the microphone and try again.",
                                       "engine": result.get("engine", "none")}, 503)
                reply = brain.handle(result["text"]) if execute else None
                return self._json({"ok": True, "text": result["text"], "engine": result.get("engine", ""),
                                   "reply": reply})
            if path == "/api/audio/settings":
                from .config import set_audio_devices

                audio = set_audio_devices(str(body.get("input_device") or ""),
                                          str(body.get("output_device") or ""))
                return self._json({"ok": True, "audio": audio})
            if path == "/api/services/test":
                service = str(body.get("service") or "")
                if service == "spotify":
                    from .spotify import search_tracks

                    r = search_tracks("test", limit=1)
                    detail = (f"found {len(r.get('tracks') or [])} track(s)" if r.get("ok") else r.get("detail", "failed"))
                    return self._json({"ok": bool(r.get("ok")), "detail": detail})
                if service == "smart_home":
                    from .smarthome import list_entities

                    r = list_entities()
                    detail = (f"{len(r.get('entities') or [])} entit(y/ies) visible" if r.get("ok") else r.get("detail", "failed"))
                    return self._json({"ok": bool(r.get("ok")), "detail": detail})
                if service == "gmail":
                    from .gmail import inbox as mail_inbox

                    r = mail_inbox(limit=1)
                    detail = (f"{len(r.get('messages') or [])} message(s) visible" if r.get("ok") else r.get("detail", "failed"))
                    return self._json({"ok": bool(r.get("ok")), "detail": detail})
                if service == "broker":
                    from .broker import broker_status

                    st = broker_status()
                    return self._json({"ok": bool(st["configured"]),
                                       "detail": f"{st['environment']} broker {'configured' if st['configured'] else 'not configured'}"})
                if service == "discord":
                    from .discord_bot import discord_status

                    st = discord_status()
                    return self._json({"ok": bool(st["configured"]),
                                       "detail": f"installed={st['installed']} configured={st['configured']}"})
                return self._json({"error": f"unknown service {service!r}"}, 400)
            if path == "/api/autonomy/set":
                from .config import AUTONOMY_ACTIONS, get_autonomy, set_autonomy
                policy = body.get("policy") if isinstance(body.get("policy"), dict) else None
                if policy:
                    for action in AUTONOMY_ACTIONS:
                        if action in policy:
                            set_autonomy(action, str(policy[action]))
                else:
                    set_autonomy(str(body.get("action") or ""), str(body.get("mode") or ""))
                return self._json({"ok": True, "autonomy": get_autonomy()})
            if path == "/api/companion/set":
                from .companion import start, status
                from .config import companion_settings, set_companion

                try:
                    saved = set_companion(
                        always_listening=body.get("always_listening"),
                        voice_replies=body.get("voice_replies"),
                        screen_watch=body.get("screen_watch"),
                        followup_seconds=body.get("followup_seconds"),
                        asr_model=body.get("asr_model"),
                    )
                except (TypeError, ValueError) as e:
                    return self._json({"error": str(e)}, 400)
                brain.voice_on = bool(saved.get("voice_replies", True))
                if saved.get("screen_watch"):
                    from .screen import start_watch

                    start_watch()
                else:
                    from .screen import stop_watch

                    stop_watch()
                if saved.get("always_listening"):
                    start(brain)
                else:
                    from .ears import stop_wake_service

                    stop_wake_service()
                return self._json({"ok": True, **status(), "settings": saved})
            if path == "/api/screen/watch":
                from .companion import set_companion as _set_comp
                from .screen import start_watch, stop_watch, watch_status

                enabled = body.get("enabled")
                if not isinstance(enabled, bool):
                    return self._json({"error": "Enabled must be true or false."}, 400)
                _set_comp(screen_watch=enabled)
                result = start_watch() if enabled else stop_watch()
                return self._json({"ok": True, **result})
            if path == "/api/screen/look":
                from .screen import describe_screen

                scr = describe_screen()
                return self._json({"ok": scr.get("via") != "abstain",
                                   "text": scr.get("text") or "",
                                   "via": scr.get("via") or ""})
            if path == "/api/models/set":
                from .config import set_default_model

                try:
                    model = set_default_model(str(body.get("model") or ""))
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
                return self._json({"ok": True, "current": model})
            if path == "/api/models/test":
                from .config import load_settings
                from .providers.base import ProviderError
                from .providers.opencode_service import call_service

                model = str(body.get("model") or load_settings().get("default_model") or "")
                try:
                    result = call_service(
                        "Reply with exactly: Zeno model online.",
                        "You are a connectivity probe. Reply with exactly the requested text.",
                        model,
                    )
                    text = str(result.get("content") or "").strip()[:160]
                    return self._json({"ok": True, "model": model, "reply": text})
                except ProviderError as e:
                    return self._json({"error": f"Model test failed: {str(e)[:220]}"}, 503)
                except Exception as e:  # noqa: BLE001
                    return self._json({"error": f"Model test failed: {str(e)[:220]}"}, 503)
            if path == "/api/wake/start":
                from .companion import start

                result = start(brain)
                return self._json({"ok": True, "detail": result.get("detail", "")})
            if path == "/api/wake/stop":
                from .ears import stop_wake_service
                result = stop_wake_service()
                return self._json({"ok": True, "detail": result.get("detail", "")})
            if path == "/api/hotkey/start":
                from .ears import start_hotkey
                combo = str(body.get("combo") or "ctrl+space").strip()[:40] or "ctrl+space"
                result = start_hotkey(brain, combo)
                if not result.get("ok"):
                    return self._json({"error": result.get("detail") or "Hotkey could not start."}, 503)
                return self._json({"ok": True, "detail": result.get("detail", "")})
            if path == "/api/privacy/purge":
                source, topic = body.get("source") or None, body.get("topic") or None
                if not source and not topic:
                    return self._json({"error": "Choose a source or topic to delete."}, 400)
                return self._json({"purged": brain.memory.purge_facts(source=source, topic=topic)})
            if path in ("/api/approve", "/api/deny"):
                # Always use the Brain's execution path, not just the DB decision flag.
                aid = int(body.get("id") or 0)
                if aid <= 0:
                    return self._json({"error": "Choose a valid approval."}, 400)
                reply = brain.handle(f"{'approve' if path == '/api/approve' else 'deny'} {aid}")
                return self._json({"ok": True, "reply": reply})
            if path == "/api/autostart/set":
                from .autostart import set_autostart, status
                if not isinstance(body.get("enabled"), bool):
                    return self._json({"error": "Enabled must be true or false."}, 400)
                ok, message = set_autostart(body["enabled"])
                return self._json({"ok": ok, "message": message, "status": status()}, 200 if ok else 500)
            if path == "/api/voice/set":
                from .voice import set_default_profile
                ok = set_default_profile(str(body.get("profile") or ""))
                if ok:
                    from .voice import current_profile
                    brain.voice_profile = current_profile()
                return self._json({"ok": True} if ok else {"error": "Choose an available voice profile."}, 200 if ok else 400)
            if path == "/api/voice/preview":
                import base64
                from .voice import SAMPLE_LINE, synthesize
                result = synthesize(SAMPLE_LINE, str(body.get("profile") or "") or None)
                if result.get("ok") and result.get("wav"):
                    return self._json({"ok": True, "engine": result["engine"],
                                       "wav_b64": base64.b64encode(Path(result["wav"]).read_bytes()).decode()})
                return self._json({"error": "No voice engine is available. Run voice setup from the terminal."}, 503)
            return self._json({"error": "Not found"}, 404)

    return Handler


def serve(brain, host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(brain))
    print(f"Zeno workspace: http://{host}:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def serve_async(brain, host: str = "127.0.0.1", port: int = 8765):
    """Start the dashboard on a background thread for service mode."""
    import threading
    server = ThreadingHTTPServer((host, port), make_handler(brain))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
