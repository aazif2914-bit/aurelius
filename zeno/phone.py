"""Phase D — phone bridge (ADB) + official-channel messaging.

Everything that SENDS (SMS via adb, Telegram, email, WhatsApp Cloud API)
runs only after an approval. Reading phone notifications is a watcher
job. ADB itself is optional: install Android platform-tools and enable
USB debugging / wireless debugging on the phone. No credentials are ever
read from the phone by ZENO.
"""
from __future__ import annotations

import re
import shutil
import smtplib
import subprocess
import time
from email.message import EmailMessage

import requests

from .config import hidden_subprocess_kwargs, load_settings

ADB_TIMEOUT = 30


def adb_path() -> str:
    found = shutil.which("adb")
    if found:
        return found
    from .config import DATA_DIR
    cand = DATA_DIR / "platform-tools" / ("adb.exe" if _is_win() else "adb")
    return str(cand) if cand.exists() else ""


def _is_win() -> bool:
    import sys
    return sys.platform == "win32"


def _adb(args: list[str], timeout: int = ADB_TIMEOUT) -> tuple[int, str]:
    exe = adb_path()
    if not exe:
        return -1, "adb not found (install Android platform-tools)"
    r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout, **hidden_subprocess_kwargs())
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def devices() -> list[dict]:
    if not adb_path():
        return []
    rc, out = _adb(["devices"])
    devs = []
    for line in out.splitlines()[1:]:
        bits = line.split()
        if len(bits) >= 2 and bits[1] == "device":
            devs.append({"serial": bits[0], "state": bits[1]})
    return devs


def device_info() -> dict:
    if not devices():
        return {"ok": False, "detail": "no authorized Android device over ADB "
                                       "(enable USB/wireless debugging first)"}
    def prop(name):
        _, out = _adb(["shell", "getprop", name])
        return out.strip()
    return {"ok": True, "model": prop("ro.product.model"),
            "brand": prop("ro.product.brand"), "android": prop("ro.build.version.release")}


def open_app(package: str) -> dict:
    rc, out = _adb(["shell", "monkey", "-p", package,
                    "-c", "android.intent.category.LAUNCHER", "1"])
    return {"ok": rc == 0, "detail": out.strip()[:200]}


def notifications(limit: int = 20) -> list[dict]:
    """Current notifications (best-effort dumpsys parse)."""
    rc, out = _adb(["shell", "dumpsys", "notification", "--noredact"])
    if rc != 0:
        return []
    items = []
    current: dict | None = None
    for line in out.splitlines():
        m = re.search(r"NotificationRecord\(.*pkg=([\w.]+)", line)
        if m:
            if current:
                items.append(current)
            current = {"package": m.group(1), "title": "", "text": ""}
            continue
        if current is not None:
            tm = re.search(r"android\.title[^:]*:\s*(.+)$", line)
            xm = re.search(r"android\.text[^:]*:\s*(.+)$", line)
            if tm and not current["title"]:
                current["title"] = tm.group(1).strip()[:120]
            if xm and not current["text"]:
                current["text"] = xm.group(1).strip()[:200]
        if len(items) >= limit:
            break
    if current and len(items) < limit:
        items.append(current)
    return items[:limit]


def call_state() -> dict:
    """Telephony call state via dumpsys (best-effort across Android versions)."""
    rc, out = _adb(["shell", "dumpsys", "telephony.registry"])
    if rc != 0:
        return {"ok": False, "detail": f"adb telephony unavailable: {out[:150]}"}
    state = "unknown"
    for line in out.splitlines():
        if "mCallState=" in line:
            state = line.split("mCallState=", 1)[1].split()[0].strip(",") or state
            break
    return {"ok": True, "call_state": state,
            "ringing": state.upper() in ("RINGING", "2")}


def answer_call() -> dict:
    """Answer an incoming call via keyevent (needs default-dialer/accessibility on many devices)."""
    rc, out = _adb(["shell", "input", "keyevent", "5"])  # KEYCODE_CALL
    return {"ok": rc == 0, "detail": out[:200] or "answer keyevent sent"}


def reject_call() -> dict:
    """Reject/end a call via keyevent (same caveat as answer_call)."""
    rc, out = _adb(["shell", "input", "keyevent", "6"])  # KEYCODE_ENDCALL
    return {"ok": rc == 0, "detail": out[:200] or "end-call keyevent sent"}


def send_sms_via_adb(number: str, text: str) -> dict:
    """Phone-initiated SMS (approval-gated by caller). Needs SMS permission app-side."""
    rc, out = _adb(["shell", "service", "call", "iphonesubinfo", "1"])
    if rc != 0:
        return {"ok": False, "detail": f"adb sms path unavailable: {out[:150]}"}
    return {"ok": False, "detail": "direct adb SMS is restricted on modern Android; "
                                   "use Telegram/WhatsApp/email channels instead"}


# ── official messaging channels (config-gated) ─────────────────────────────

def _cfg_block(name: str) -> dict:
    return load_settings().get(name) or {}


def telegram_status() -> dict:
    blk = _cfg_block("telegram")
    return {"configured": bool(blk.get("bot_token") and blk.get("chat_id"))}


def send_telegram(text: str) -> dict:
    blk = _cfg_block("telegram")
    if not telegram_status()["configured"]:
        return {"ok": False, "detail": "telegram not configured "
                                       "(config.json: telegram.bot_token/chat_id)"}
    r = requests.post(f"https://api.telegram.org/bot{blk['bot_token']}/sendMessage",
                      json={"chat_id": blk["chat_id"], "text": text[:4000]},
                      timeout=30)
    return {"ok": r.status_code < 400, "detail": f"telegram HTTP {r.status_code}"}


def send_email(to: str, subject: str, body: str) -> dict:
    blk = _cfg_block("smtp")
    if not blk.get("host"):
        return {"ok": False, "detail": "smtp not configured (config.json: smtp.*)"}
    try:
        msg = EmailMessage()
        msg["From"] = blk.get("from") or blk.get("username") or "zeno@localhost"
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(blk["host"], int(blk.get("port") or 587), timeout=30) as s:
            s.starttls()
            if blk.get("username"):
                s.login(blk["username"], blk.get("password") or "")
            s.send_message(msg)
        return {"ok": True, "detail": f"email sent to {to}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:250]}


def send_whatsapp(to_phone: str, text: str) -> dict:
    blk = _cfg_block("whatsapp")
    if not (blk.get("token") and blk.get("phone_number_id")):
        return {"ok": False, "detail": "WhatsApp Cloud API not configured "
                                       "(config.json: whatsapp.token/phone_number_id)"}
    ver = blk.get("graph_version") or "v22.0"
    r = requests.post(
        f"https://graph.facebook.com/{ver}/{blk['phone_number_id']}/messages",
        headers={"Authorization": f"Bearer {blk['token']}"},
        json={"messaging_product": "whatsapp", "to": to_phone,
              "type": "text", "text": {"body": text[:4000]}},
        timeout=30)
    return {"ok": r.status_code < 400, "detail": f"whatsapp HTTP {r.status_code}"}


def relay_notifications(memory, limit: int = 10) -> dict:
    """Watcher job: phone notifications -> memory facts (deduped by pkg+title)."""
    if not adb_path() or not devices():
        return {"ok": False, "reason": "no adb device"}
    items = notifications(limit=limit)
    added = 0
    for n in items:
        text = f"[{n.get('package')}] {n.get('title')}: {n.get('text')}".strip()
        if len(text) > 25 and memory.remember(text, source="android-notifications",
                                               topic="phone"):
            added += 1
    memory.audit("phone", "notifications_relayed", f"new={added}")
    return {"ok": True, "seen": len(items), "new": added}


def capabilities() -> dict:
    return {"adb": bool(adb_path()), "devices": len(devices()),
            "telegram": telegram_status()["configured"],
            "smtp": bool(_cfg_block("smtp").get("host")),
            "whatsapp": bool(_cfg_block("whatsapp").get("token"))}
