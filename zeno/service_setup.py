"""Shared, redacted connection checks for the local dashboard."""
from __future__ import annotations

import importlib.util
import re
import time

from . import broker, discord_bot, ecommerce, gmail, phone, smarthome, spotify

_results: dict[str, tuple[float, dict]] = {}


def android_check() -> dict:
    if not phone.adb_path():
        return {"state": "Dependency missing", "detail": "Install Android platform-tools.", "devices": []}
    try:
        code, output = phone._adb(["devices"], timeout=4)
    except (OSError, TimeoutError, phone.subprocess.TimeoutExpired):
        code, output = -1, ""
    devices = [{"serial": serial, "state": state} for serial, state in
               re.findall(r"(?m)^([^\s]+)\t(device|unauthorized|offline)\s*$", output)]
    if code:
        state, detail = "Unreachable", "ADB did not respond."
    elif any(device["state"] == "device" for device in devices):
        state, detail = "Connected", "An authorized Android device is available."
    elif any(device["state"] == "unauthorized" for device in devices):
        state, detail = "Authorization required", "Unlock your phone and accept its USB debugging prompt."
    elif devices:
        state, detail = "Unreachable", "Reconnect your Android device."
    else:
        state, detail = "Needs setup", "Connect an Android device with USB debugging enabled."
    return {"state": state, "detail": detail, "devices": devices}


def _tuya_entries():
    return [dev for dev in smarthome.tuya_devices() if dev.get("ip") and dev.get("key")]


def statuses() -> dict:
    settings = {
        "smart_home": smarthome.home_status(),
        "spotify": spotify.spotify_status(),
        "discord": discord_bot.discord_status(),
        "broker": broker.broker_status(),
        "gmail": gmail.gmail_status(),
        "woocommerce": ecommerce.store_connection(),
        "tuya": {"configured": bool(_tuya_entries())},
    }
    data = {}
    for key, setting in settings.items():
        configured = bool(setting.get("configured"))
        state = "Unverified" if configured else "Needs setup"
        detail = ""
        if configured and key == "tuya" and importlib.util.find_spec("tinytuya") is None:
            state, detail = "Dependency missing", "Install the optional tinytuya package."
        elif configured and key == "discord" and not setting.get("installed"):
            state, detail = "Dependency missing", "Install discord.py to run the bot."
        cached = _results.get(key)
        if state == "Unverified" and cached and time.monotonic() - cached[0] < 300:
            state, detail = cached[1]["state"], cached[1]["detail"]
        data[key] = {"configured": configured, "state": state, "detail": detail}
    cached_phone = _results.get("android")
    data["android"] = (cached_phone[1] if cached_phone and time.monotonic() - cached_phone[0] < 30 else
                       {"state": "Unverified", "detail": "Test to check for an authorized phone."} if phone.adb_path() else
                       {"state": "Dependency missing", "detail": "Install Android platform-tools."})
    return data


def _tuya_probe() -> dict:
    import tinytuya

    for entry in _tuya_entries():
        device = tinytuya.Device(str(entry["id"]), entry["ip"], entry["key"])
        device.set_socketTimeout(3)
        result = device.status()
        if not isinstance(result, dict) or not isinstance(result.get("dps"), dict):
            return {"ok": False, "detail": "Unable to read Tuya device state."}
    return {"ok": True}


def _woocommerce_probe() -> dict:
    return {"ok": isinstance(ecommerce.woo_request("products?per_page=1"), list)}


def probe(service: str) -> dict | None:
    if service == "android":
        result = android_check()
        _results[service] = time.monotonic(), result
        return result
    probes = {
        "smart_home": smarthome.list_entities,
        "spotify": lambda: spotify.search_tracks("test", limit=1),
        "discord": discord_bot.test_discord_connection,
        "broker": broker.test_broker_connection,
        "gmail": lambda: gmail.inbox(limit=1),
        "woocommerce": _woocommerce_probe,
        "tuya": _tuya_probe,
    }
    if service not in probes:
        return None
    before = statuses()[service]
    if before["state"] in ("Needs setup", "Dependency missing"):
        return before
    try:
        checked = probes[service]()
    except Exception as error:
        checked = {"ok": False, "detail": str(error)}
    if checked.get("ok"):
        state, detail = "Connected", "Read-only check passed."
        if service == "spotify":
            detail = "Catalog access verified. Playback requires a user access token."
    elif re.search(r"HTTP(?: Error)? (?:401|403)\b|authenticat|invalid credential|login failed",
                   str(checked.get("detail", "")), re.I):
        state, detail = "Authorization required", "Check your credentials and permissions."
    else:
        state, detail = "Unreachable", "The read-only check failed. Check the service and try again."
    result = {"configured": True, "state": state, "detail": detail}
    _results[service] = time.monotonic(), result
    return result
