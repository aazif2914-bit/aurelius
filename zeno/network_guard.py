"""Phase G — network guard (your own network only) + PIN vault.

Scanning is defensive and scoped: local subnet + ARP table + listening
ports on THIS machine. Remote targets are refused by design. The vault
replaces biometrics: a salted PBKDF2 PIN hash stored locally — ZENO
never identifies people from faces/voices.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from .config import hidden_subprocess_kwargs, DATA_DIR

BASELINE_FILE = DATA_DIR / "net_baseline.json"
PIN_FILE = DATA_DIR / "pin_vault.json"


def local_network() -> ipaddress.IPv4Network | None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ipaddress.IPv4Network(ip + "/24", strict=False)
    except Exception:
        return None


def _ping(ip: str) -> bool:
    flag = "-n" if sys.platform == "win32" else "-c"
    try:
        r = subprocess.run(["ping", flag, "1", "-w", "400" if sys.platform == "win32" else "400", ip],
                           capture_output=True, timeout=5, **hidden_subprocess_kwargs())
        return r.returncode == 0
    except Exception:
        return False


def parse_arp(text: str) -> list[dict]:
    """Parse `arp -a` output (Windows + POSIX shapes) into {ip, mac}."""
    out = []
    for line in (text or "").splitlines():
        m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", line)
        if m:
            out.append({"ip": m.group(1), "mac": m.group(2).lower()})
    return out


def scan_network(max_hosts: int = 254, workers: int = 32) -> dict:
    """Ping-sweep the local /24 then read the ARP table. Local network only."""
    net = local_network()
    if net is None:
        return {"ok": False, "detail": "could not determine local network"}
    hosts = [str(ip) for ip in list(net.hosts())[:max_hosts]]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(_ping, hosts))
    try:
        r = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=30, **hidden_subprocess_kwargs())
        devices = parse_arp(r.stdout or "")
    except Exception:
        devices = []
    return {"ok": True, "network": str(net), "devices": devices,
            "alive": len(devices)}


def parse_listeners(text: str) -> list[dict]:
    """Parse `netstat -ano` (Windows) listening rows into {port, pid}."""
    out = []
    for line in (text or "").splitlines():
        if "LISTENING" not in line.upper():
            continue
        parts = line.split()
        if len(parts) >= 5:
            local = parts[1]
            port = local.rsplit(":", 1)[-1]
            out.append({"local": local, "port": port, "pid": parts[-1]})
    return out[:50]


def listening_ports() -> dict:
    try:
        if sys.platform == "win32":
            r = subprocess.run(["netstat", "-ano"], capture_output=True,
                               text=True, timeout=30, **hidden_subprocess_kwargs())
            return {"ok": True, "sources": parse_listeners(r.stdout or "")}
        r = subprocess.run(["ss", "-tlnp"], capture_output=True, text=True, timeout=30, **hidden_subprocess_kwargs())
        rows = []
        for line in (r.stdout or "").splitlines()[1:]:
            if "LISTEN" in line:
                rows.append({"raw": line.strip()[:120]})
        return {"ok": True, "sources": rows[:50]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:200]}


def watch_urls(urls: list[str]) -> list[dict]:
    """Cloud watchtower: HTTP status + latency for YOUR urls."""
    out = []
    for u in urls:
        t0 = time.time()
        try:
            r = requests.get(u, timeout=15, headers={"User-Agent": "ZENO Watchtower"})
            out.append({"url": u, "ok": r.status_code < 400,
                        "status": r.status_code,
                        "ms": round((time.time() - t0) * 1000)})
        except Exception as e:  # noqa: BLE001
            out.append({"url": u, "ok": False, "detail": str(e)[:150]})
    return out


def save_baseline(devices: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BASELINE_FILE.write_text(json.dumps(devices, indent=2), encoding="utf-8")


def sentry_compare(devices: list[dict]) -> dict:
    """New devices vs saved baseline (sentry_protocol, read-only compare)."""
    try:
        base = json.loads(BASELINE_FILE.read_text(encoding="utf-8")) \
            if BASELINE_FILE.exists() else []
    except Exception:
        base = []
    known = {d.get("mac") for d in base}
    new = [d for d in devices if d.get("mac") not in known]
    return {"baseline": len(base), "current": len(devices),
            "new_devices": new, "alert": bool(base and new)}


# ── PIN vault (biometric replacement) ──────────────────────────────────────

def _pin_hash(pin: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 200_000).hex()


def vault_set(pin: str) -> dict:
    if not pin or len(pin) < 4:
        return {"ok": False, "detail": "PIN needs at least 4 characters"}
    salt = os.urandom(16)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PIN_FILE.write_text(json.dumps({
        "salt": base64.b64encode(salt).decode(),
        "hash": _pin_hash(pin, salt),
        "created_at": time.time(),
    }), encoding="utf-8")
    return {"ok": True}


def vault_verify(pin: str) -> bool:
    try:
        data = json.loads(PIN_FILE.read_text(encoding="utf-8"))
        salt = base64.b64decode(data["salt"])
        return _pin_hash(pin, salt) == data.get("hash")
    except Exception:
        return False


def vault_status() -> dict:
    return {"set": PIN_FILE.exists()}
