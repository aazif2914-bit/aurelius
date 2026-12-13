"""Routes: geocode places (OpenStreetMap Nominatim, no key) and compute
great-circle route maths. No live traffic/routing engine — distances are
straight-line (great-circle) with an estimated road factor.
"""
from __future__ import annotations

import math

import requests

_HEADERS = {"User-Agent": "Mozilla/5.0 (ZENO routes)"}


def geocode(place: str) -> dict:
    q = (place or "").strip()
    if not q:
        return {"ok": False, "detail": "place required"}
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": q, "format": "json", "limit": 1},
                     headers=_HEADERS, timeout=25)
    r.raise_for_status()
    rows = r.json() or []
    if not rows:
        return {"ok": False, "detail": f"place not found: {q}"}
    row = rows[0]
    return {"ok": True, "name": row.get("display_name", q),
            "lat": float(row["lat"]), "lon": float(row["lon"])}


def great_circle(a: dict, b: dict) -> float:
    lat1, lon1 = math.radians(a["lat"]), math.radians(a["lon"])
    lat2, lon2 = math.radians(b["lat"]), math.radians(b["lon"])
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


def route(from_place: str, to_place: str) -> dict:
    src = geocode(from_place)
    if not src.get("ok"):
        return {"ok": False, "detail": f"could not geocode origin: {src.get('detail')}"}
    dst = geocode(to_place)
    if not dst.get("ok"):
        return {"ok": False, "detail": f"could not geocode destination: {dst.get('detail')}"}
    straight = great_circle(src, dst)
    return {"ok": True, "from": src, "to": dst,
            "straight_km": round(straight, 1),
            "est_road_km": round(straight * 1.3, 1),
            "note": "Great-circle distance; road estimate applies a 1.3x factor. "
                    "Open Google/OSM for turn-by-turn directions."}
