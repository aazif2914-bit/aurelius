"""Update checks against GitHub (read-only check; apply is git pull --ff-only)."""
from __future__ import annotations

import subprocess

import requests

from .config import ROOT

_REPO = "aazif2914/zeno"


def check_latest() -> dict:
    try:
        r = requests.get(f"https://api.github.com/repos/{_REPO}/commits/main",
                         headers={"User-Agent": "ZENO updater", "Accept": "application/vnd.github+json"},
                         timeout=25)
        r.raise_for_status()
        data = r.json()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"update check failed: {str(e)[:200]}"}
    sha = data.get("sha") or ""
    msg = ((data.get("commit") or {}).get("message") or "").splitlines()
    return {"ok": True, "sha": sha[:12], "message": msg[0] if msg else "",
            "date": ((data.get("commit") or {}).get("committer") or {}).get("date"),
            "note": "Run `update apply` (deploy policy) to fast-forward a git checkout."}


def apply_update() -> dict:
    if not (ROOT / ".git").exists():
        return {"ok": False, "detail": "not a git checkout — download the new ZENO.zip from GitHub instead"}
    r = subprocess.run(["git", "-C", str(ROOT), "pull", "--ff-only"],
                       capture_output=True, text=True, timeout=300)
    out = ((r.stdout or "") + (r.stderr or "")).strip()
    return {"ok": r.returncode == 0, "detail": out[:500] or "already up to date"}
