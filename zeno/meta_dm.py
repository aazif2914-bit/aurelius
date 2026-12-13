"""Instagram DM conversations (read-only) via the Meta Graph API.

Needs a Meta token (Keys Hub `meta`) and your IG business id
(`instagram.business_id` in config.json). Listing threads only — sending
replies would go through the normal approval-gated send path.
"""
from __future__ import annotations

import requests

from .config import load_settings, resolve_key


def _cfg() -> tuple[str, str]:
    token = resolve_key("meta")
    ig_id = str((load_settings().get("instagram") or {}).get("business_id") or "").strip()
    return token, ig_id


def list_conversations(limit: int = 10) -> dict:
    token, ig_id = _cfg()
    if not token or not ig_id:
        return {"ok": False, "detail": "Instagram DM not connected — set a Meta token in the Keys Hub "
                                       "and instagram.business_id in config/config.json"}
    r = requests.get(f"https://graph.facebook.com/v21.0/{ig_id}/conversations",
                     params={"platform": "instagram", "fields": "participants,updated_time",
                             "access_token": token, "limit": int(limit)}, timeout=30)
    if r.status_code >= 400:
        return {"ok": False, "detail": f"Meta HTTP {r.status_code}: {r.text[:250]}"}
    rows = (r.json() or {}).get("data") or []
    conversations = []
    for row in rows:
        names = [p.get("username") or p.get("name") or "?"
                 for p in ((row.get("participants") or {}).get("data") or [])]
        conversations.append({"id": row.get("id"), "participants": names,
                              "updated_time": row.get("updated_time")})
    return {"ok": True, "conversations": conversations}
