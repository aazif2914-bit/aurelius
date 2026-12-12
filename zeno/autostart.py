"""OS autostart for the ZENO desktop app (window + scheduler daemon).

When enabled, ZENO opens its app window automatically at next login:
- Windows: a .bat in the per-user Startup folder running `main.py app`
- macOS: a LaunchAgent plist (RunAtLoad)
- Linux: a systemd --user unit (best-effort `systemctl --user enable`)

The setting is mirrored in config.json (`autostart`: true/false) so the
dashboard toggle and `autostart on|off` command stay in sync. Everything
is per-user: no admin rights, removable anytime with `autostart off`.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .config import CONFIG_DIR, DATA_DIR, ROOT

SERVICE_NAME = "zeno"


def _venv_python() -> str:
    cand = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32"
                             else "bin/python")
    return str(cand) if cand.exists() else sys.executable


def autostart_path(platform_name: str | None = None, home: Path | None = None,
                   appdata: str | None = None) -> Path:
    system = (platform_name or sys.platform).lower()
    home = home or Path.home()
    if system.startswith("win"):
        base = Path(appdata or os.environ.get("APPDATA", str(home / "AppData/Roaming")))
        return (base / "Microsoft" / "Windows" / "Start Menu" / "Programs"
                / "Startup" / "ZENO.bat")
    if system == "darwin":
        return home / "Library" / "LaunchAgents" / "com.zeno.agent.plist"
    return home / ".config" / "systemd" / "user" / "zeno.service"


def _win_bat_content() -> str:
    if getattr(sys, "frozen", False):
        return f'@echo off\r\n"{sys.executable}" app\r\n'
    return ('@echo off\r\n'
            f'cd /d "{ROOT}"\r\n'
            f'"{_venv_python()}" "{ROOT / "main.py"}" app\r\n')


def _plist_content() -> str:
    if getattr(sys, "frozen", False):
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.zeno.agent</string>
  <key>ProgramArguments</key>
  <array>
    <string>{sys.executable}</string>
    <string>app</string>
  </array>
  <key>WorkingDirectory</key><string>{ROOT}</string>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>{DATA_DIR / "autostart.log"}</string>
  <key>StandardErrorPath</key><string>{DATA_DIR / "autostart.log"}</string>
</dict>
</plist>
"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.zeno.agent</string>
  <key>ProgramArguments</key>
  <array>
    <string>{_venv_python()}</string>
    <string>{ROOT / "main.py"}</string>
    <string>app</string>
  </array>
  <key>WorkingDirectory</key><string>{ROOT}</string>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>{DATA_DIR / "autostart.log"}</string>
  <key>StandardErrorPath</key><string>{DATA_DIR / "autostart.log"}</string>
</dict>
</plist>
"""


def _unit_content() -> str:
    if getattr(sys, "frozen", False):
        return f"""[Unit]
Description=ZENO personal agent (desktop app + scheduler)
After=network.target

[Service]
Type=simple
WorkingDirectory={ROOT}
ExecStart={sys.executable} app
Restart=on-failure

[Install]
WantedBy=default.target
"""
    return f"""[Unit]
Description=ZENO personal agent (dashboard + scheduler)
After=network.target

[Service]
Type=simple
WorkingDirectory={ROOT}
ExecStart={_venv_python()} {ROOT / "main.py"} app
Restart=on-failure

[Install]
WantedBy=default.target
"""


def _setting_enabled() -> bool:
    try:
        cfg = json.loads((CONFIG_DIR / "config.json").read_text(encoding="utf-8"))
        return bool(cfg.get("autostart"))
    except Exception:
        return False


def _write_setting(enabled: bool) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    path = CONFIG_DIR / "config.json"
    cfg = {}
    try:
        cfg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        cfg = {}
    cfg["autostart"] = bool(enabled)
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def status() -> dict:
    path = autostart_path()
    return {"platform": sys.platform,
            "registered": path.exists(),
            "path": str(path),
            "setting_enabled": _setting_enabled()}


def set_autostart(enabled: bool, out=print) -> tuple[bool, str]:
    """Enable/disable login autostart. Returns (registered_now, message)."""
    path = autostart_path()
    system = sys.platform.lower()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        if system.startswith("win"):
            path.write_text(_win_bat_content(), encoding="utf-8")
        elif system == "darwin":
            path.write_text(_plist_content(), encoding="utf-8")
        else:
            path.write_text(_unit_content(), encoding="utf-8")
            try:
                subprocess.run(["systemctl", "--user", "daemon-reload"],
                               capture_output=True, timeout=30)
                subprocess.run(["systemctl", "--user", "enable", "zeno.service"],
                               capture_output=True, timeout=30)
            except Exception:
                pass  # unit file written; user can enable manually
        _write_setting(True)
        msg = (f"ZENO will start automatically at next login ({path}). "
               "It opens the ZENO app window with its scheduler running.")
        out(f"[autostart] {msg}")
        return path.exists(), msg
    # disable
    removed = False
    try:
        if path.exists():
            path.unlink()
            removed = True
    except OSError:
        pass
    if not system.startswith("win") and system != "darwin":
        try:
            subprocess.run(["systemctl", "--user", "disable", "zeno.service"],
                           capture_output=True, timeout=30)
        except Exception:
            pass
    _write_setting(False)
    msg = ("Autostart off, Boss. ZENO will no longer start at login."
           if removed else "Autostart was not registered; setting cleared.")
    out(f"[autostart] {msg}")
    return False, msg
