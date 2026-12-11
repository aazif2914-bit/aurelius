#!/usr/bin/env python3
"""AURELIUS bootstrap (stdlib only).

First run: creates .venv, installs requirements, probes for OpenCode
(local CLI and/or the desktop app's bundled CLI), then launches the agent.
Later runs are instant. One-line launch for friends:

    python aurelius.py          (or run.ps1 / run.sh / Aurelius.bat)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
STAMP = VENV / ".aurelius-stamp"
PY = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def _run(cmd, **kw):
    print("[bootstrap]", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, cwd=str(ROOT), **kw)


def desktop_cli_present() -> bool:
    appdata = os.environ.get("APPDATA", "")
    base = Path(appdata) / "ai.opencode.desktop" / "cli" if appdata else None
    if base and base.is_dir():
        exe = "opencode-cli.exe" if sys.platform == "win32" else "opencode-cli"
        if any((d / exe).exists() for d in base.glob("*")):
            return True
    return False


def ensure_venv() -> None:
    if PY.exists() and STAMP.exists():
        return
    if not PY.exists():
        _run([sys.executable, "-m", "venv", str(VENV)], check=True)
    req_stamp = (ROOT / "requirements.txt").read_text(encoding="utf-8", errors="replace")
    old = STAMP.read_text(encoding="utf-8", errors="replace") if STAMP.exists() else ""
    if old != req_stamp:
        _run([str(PY), "-m", "pip", "install", "--quiet", "--upgrade", "pip"], check=False)
        _run([str(PY), "-m", "pip", "install", "--quiet", "-r", "requirements.txt"], check=True)
        STAMP.write_text(req_stamp, encoding="utf-8")
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "config").mkdir(exist_ok=True)


def report_connectivity() -> None:
    local = shutil.which("opencode")
    desk = desktop_cli_present()
    print(f"[bootstrap] OpenCode local CLI: {local or 'not found'}")
    print(f"[bootstrap] OpenCode desktop service CLI: {'found' if desk else 'not found'}")
    if not local and not desk:
        print("[bootstrap] No OpenCode found — AURELIUS will use any API keys you fill in "
              "(Keys Hub), and you can install OpenCode later: https://opencode.ai")


def maybe_voice_setup() -> None:
    """First-launch voice picker: only on interactive launches, only once."""
    state = ROOT / "config" / "voice_state.json"
    if state.exists():
        try:
            import json
            if json.loads(state.read_text(encoding="utf-8")).get("chosen"):
                return
        except Exception:
            pass
    print("[bootstrap] First-launch voice setup: hear samples, pick your voice.")
    print("[bootstrap] (skip next time with AURELIUS_SKIP_VOICE_SETUP=1)")
    code = ("from aurelius.voice_setup import run_setup; run_setup()")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    _run([str(PY), "-c", code], env=env)


def maybe_opencode_setup() -> None:
    """First-setup OpenCode auto-install (interactive launches only).

    Runs inside the venv so requests/Pillow are available. Any failure is
    non-fatal: AURELIUS continues on API-key paths. Opt out with
    AURELIUS_SKIP_OPENCODE_INSTALL=1 or --skip-opencode.
    """
    code = ("from aurelius.opencode_setup import ensure_for_setup; "
            "ensure_for_setup()")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    _run([str(PY), "-c", code], env=env)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--check" in argv:
        report_connectivity()
        print(f"[bootstrap] venv ready: {PY.exists()}")
        return 0
    ensure_venv()
    report_connectivity()
    if "--no-launch" in argv:
        return 0
    interactive = sys.stdin is not None and sys.stdin.isatty()
    if interactive and not os.environ.get("AURELIUS_SKIP_VOICE_SETUP") \
            and "--skip-voice" not in argv:
        maybe_voice_setup()
    _oc_missing = not shutil.which("opencode") and not desktop_cli_present() \
        and not (ROOT / "data" / "tools" / "opencode"
                 / ("opencode.exe" if sys.platform == "win32" else "opencode")).exists()
    if interactive and _oc_missing \
            and not os.environ.get("AURELIUS_SKIP_OPENCODE_INSTALL") \
            and "--skip-opencode" not in argv:
        maybe_opencode_setup()
    extra = [a for a in argv if a not in ("--no-launch", "--skip-voice", "--skip-opencode")]
    return _run([str(PY), str(ROOT / "main.py"), *extra]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
