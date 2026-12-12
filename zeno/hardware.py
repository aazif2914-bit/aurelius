"""Phase H — hardware interfaces: IoT bridge (your devices) + drone planner.

IoT: devices you declare in config.json under "iot" —
  {"name": "lamp", "type": "webhook", "url": "http://192.168.1.50/on"}
  {"name": "relay1", "type": "mqtt", "topic": "home/relay1/set"}
MQTT needs the optional `paho-mqtt` package; webhook uses plain requests.

Drones: mission PLANNER + SIMULATOR + flight LOG only. No autonomous
flight, no hardware control — estimates battery/distance from waypoints
so missions can be reviewed safely before any real flight under local law.
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from pathlib import Path

import requests

from .config import DATA_DIR, load_settings

MISSIONS_FILE = DATA_DIR / "drone_missions.json"


# ── IoT ────────────────────────────────────────────────────────────────────

def iot_devices() -> list[dict]:
    cfg = load_settings()
    return list(cfg.get("iot") or [])


def iot_send(name: str, message: str) -> dict:
    dev = next((d for d in iot_devices() if str(d.get("name")).lower() == name.lower()), None)
    if dev is None:
        return {"ok": False, "detail": f"device {name!r} not in config iot[] list"}
    dtype = str(dev.get("type") or "webhook").lower()
    if dtype == "webhook":
        try:
            r = requests.post(str(dev.get("url") or ""), timeout=15,
                              json={"value": message})
            return {"ok": r.status_code < 400, "detail": f"HTTP {r.status_code}"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": str(e)[:200]}
    if dtype == "mqtt":
        try:
            import paho.mqtt.client as mqtt  # type: ignore

            client = mqtt.Client()
            client.connect(str(dev.get("host") or "localhost"),
                           int(dev.get("port") or 1883), 30)
            client.publish(str(dev.get("topic") or name), message)
            client.disconnect()
            return {"ok": True, "detail": f"mqtt -> {dev.get('topic')}"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": f"mqtt unavailable ({e}); "
                                           "pip install paho-mqtt"}
    return {"ok": False, "detail": f"unknown iot device type {dtype!r}"}


# ── drone planner / simulator ──────────────────────────────────────────────

def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def plan_mission(name: str, waypoints: list[tuple[float, float]],
                 cruise_ms: float = 8.0, battery_wh: float = 60.0) -> dict:
    """Estimate distance/time/battery. Simulator only — never flies anything."""
    if len(waypoints) < 2:
        return {"ok": False, "detail": "need at least 2 waypoints (lat,lng)"}
    dist = sum(_haversine_m(*waypoints[i], *waypoints[i + 1])
               for i in range(len(waypoints) - 1))
    seconds = dist / cruise_ms if cruise_ms else 0
    # Rough draw: 120 W cruise is typical for a small quad; be conservative.
    energy_wh = 120 * (seconds / 3600)
    missions = _load_missions()
    missions[name] = {"name": name, "waypoints": waypoints,
                      "distance_m": round(dist, 1),
                      "eta_s": round(seconds),
                      "energy_wh": round(energy_wh, 2),
                      "battery_pct": round(100 * energy_wh / battery_wh, 1)
                      if battery_wh else None,
                      "created_at": time.time()}
    _save_missions(missions)
    m = missions[name]
    return {"ok": True, **m,
            "warnings": (["battery estimate exceeds reserve — shorten mission"]
                         if (m["battery_pct"] or 0) > 70 else [])}


def simulate_mission(name: str) -> dict:
    missions = _load_missions()
    m = missions.get(name)
    if not m:
        return {"ok": False, "detail": f"no mission {name!r} — `drone plan` first"}
    return {"ok": True, "simulated": True, "mission": m,
            "note": "SIMULATION ONLY. No drone was flown. Check local aviation "
                    "rules, airspace and weather before any real flight."}


def list_missions() -> list[str]:
    return sorted(_load_missions().keys())


def _load_missions() -> dict:
    try:
        return json.loads(MISSIONS_FILE.read_text(encoding="utf-8")) \
            if MISSIONS_FILE.exists() else {}
    except Exception:
        return {}


def _save_missions(missions: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MISSIONS_FILE.write_text(json.dumps(missions, indent=2), encoding="utf-8")


def airspace_checklist(lat: float, lng: float) -> dict:
    """Honest offline checklist — no live airspace API is wired (needs a
    keyed aviation data provider); this never claims airspace is clear."""
    return {"ok": True, "lat": lat, "lng": lng,
            "status": "unknown — no live airspace data source configured",
            "checklist": [
                "Check your national aviation app/map for controlled airspace",
                "Stay below local altitude limits and away from airports",
                "Check weather + wind at altitude before flying",
                "Keep visual line of sight; never fly over crowds",
                "Register the drone if your jurisdiction requires it",
            ]}
