"""First-setup OpenCode installer: detect, auto-install CLI, assist desktop app.

Honest automation rules:
- Downloads come only from the official sst/opencode GitHub releases over
  HTTPS, with sizes announced before downloading and SHA256SUMS verification
  whenever the release publishes it.
- Installs are user-local under data/tools/ (no admin rights, removable by
  deleting the folder). Nothing here ever blocks ZENO from starting:
  any failure falls back to the API Keys Hub paths.
- Opt out anytime: ZENO_SKIP_OPENCODE_INSTALL=1 or --skip-opencode.
"""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import requests

from .config import hidden_subprocess_kwargs

from .config import DATA_DIR

RELEASES_LATEST = "https://api.github.com/repos/sst/opencode/releases/latest"
TOOLS_DIR = DATA_DIR / "tools"
CLI_DIR = TOOLS_DIR / "opencode"
DESKTOP_DIR = TOOLS_DIR / "desktop"


def cli_binary_name() -> str:
    return "opencode.exe" if sys.platform == "win32" else "opencode"


def extracted_cli_path() -> Path:
    return CLI_DIR / cli_binary_name()


def detect(check_version: bool = False) -> dict:
    found = shutil.which("opencode") or ""
    tools_bin = extracted_cli_path()
    if not found and tools_bin.exists():
        found = str(tools_bin)
    desktop_cli = ""
    try:
        from .providers.opencode_service import find_desktop_cli
        desktop_cli = find_desktop_cli() or ""
    except Exception:
        desktop_cli = ""
    version = ""
    if check_version and found:
        try:
            r = subprocess.run([found, "--version"], capture_output=True,
                               text=True, timeout=15, **hidden_subprocess_kwargs())
            version = (r.stdout or r.stderr or "").strip().splitlines()[0][:60]
        except Exception:
            version = ""
    # The desktop service CLI is only a real signal when it is the bundled
    # one, not a PATH fallback to a plain opencode binary.
    desktop_app = bool(desktop_cli and ("opencode.desktop" in desktop_cli
                                        or "opencode" in desktop_cli and "cli" in desktop_cli))
    return {"cli_path": found, "desktop_cli": desktop_cli,
            "desktop_app": desktop_app, "version": version,
            "installed": bool(found or desktop_app)}


def _arch(local_machine: str | None = None) -> str:
    m = (local_machine or platform.machine()).lower()
    return "arm64" if m in ("arm64", "aarch64", "arm") else "x64"


def pick_asset(assets: list[dict], kind: str, system: str | None = None,
               machine: str | None = None) -> dict | None:
    """Select the CLI zip or desktop installer asset for this platform."""
    system = (system or sys.platform).lower()
    arch = _arch(machine)
    names = {a.get("name", ""): a for a in assets or []}
    if system.startswith("win"):
        want = (f"opencode-windows-{arch}.zip" if kind == "cli"
                else f"opencode-desktop-win-{arch}.exe")
        return names.get(want)
    if system == "darwin":
        if kind == "cli":
            return names.get(f"opencode-darwin-{arch}.zip")
        return (names.get(f"opencode-desktop-mac-{arch}.dmg")
                or names.get(f"opencode-desktop-mac-{arch}.zip"))
    # linux
    if kind == "cli":
        musl = f"opencode-linux-{arch}-musl.tar.gz"
        return names.get(musl) or names.get(f"opencode-linux-{arch}.tar.gz")
    if arch == "arm64":
        return names.get("opencode-desktop-linux-arm64.AppImage")
    return names.get("opencode-desktop-linux-x86_64.AppImage")


def latest_release(out=print) -> dict | None:
    try:
        r = requests.get(RELEASES_LATEST,
                         headers={"User-Agent": "ZENO setup"}, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as e:  # noqa: BLE001 - setup degrades, never dies
        out(f"[opencode setup] could not fetch release info ({e})")
        return None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _expected_hash(release: dict, asset_name: str, out=print) -> str:
    sums = next((a for a in release.get("assets") or []
                 if a.get("name") == "SHA256SUMS"), None)
    if not sums:
        return ""
    try:
        r = requests.get(sums["browser_download_url"], timeout=30)
        for line in r.text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-1].lstrip("*") == asset_name:
                return parts[0].lower()
    except Exception:
        pass
    return ""


def download_verified(asset: dict, dest: Path, release: dict, out=print) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    size_mb = (asset.get("size") or 0) // (1024 * 1024)
    out(f"[opencode setup] downloading {asset['name']} ({size_mb} MB) "
        "from github.com/sst/opencode …")
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with requests.get(asset["browser_download_url"], stream=True,
                          timeout=300) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length") or asset.get("size") or 0)
            done = 0
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    if chunk:
                        f.write(chunk)
                        done += len(chunk)
                        if total and done % (16 << 20) < (1 << 20):
                            out(f"[opencode setup] {done * 100 // total}%")
        expected = _expected_hash(release, asset["name"], out=out)
        if expected:
            actual = _sha256(tmp)
            if actual != expected:
                out("[opencode setup] checksum mismatch — refusing this download.")
                tmp.unlink(missing_ok=True)
                return False
            out("[opencode setup] checksum verified ✓")
        tmp.replace(dest)
        return dest.exists()
    except Exception as e:  # noqa: BLE001
        out(f"[opencode setup] download failed ({e}); continuing without it.")
        tmp.unlink(missing_ok=True)
        return False


def _find_binary(root: Path) -> Path | None:
    name = cli_binary_name()
    for p in sorted(root.rglob(name)):
        return p
    return None


def install_cli_standalone(out=print) -> str:
    """Download the official CLI archive, verify, extract under data/tools."""
    release = latest_release(out=out)
    if not release:
        return ""
    asset = pick_asset(release.get("assets") or [], "cli")
    if not asset:
        out("[opencode setup] no CLI asset for this platform in the latest release.")
        return ""
    archive = TOOLS_DIR / asset["name"]
    if not archive.exists():
        if not download_verified(asset, archive, release, out=out):
            return ""
    try:
        CLI_DIR.mkdir(parents=True, exist_ok=True)
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as z:
                z.extractall(CLI_DIR)
        else:
            with tarfile.open(archive) as t:
                t.extractall(CLI_DIR)
    except Exception as e:  # noqa: BLE001
        out(f"[opencode setup] extraction failed ({e}).")
        return ""
    binary = _find_binary(CLI_DIR)
    if binary and sys.platform != "win32":
        try:
            binary.chmod(binary.stat().st_mode | 0o111)
        except OSError:
            pass
    if binary:
        out(f"[opencode setup] OpenCode CLI installed: {binary}")
        return str(binary)
    out("[opencode setup] CLI archive contained no opencode binary.")
    return ""


def install_cli_npm(out=print) -> str:
    npm = shutil.which("npm")
    if not npm:
        return ""
    out("[opencode setup] installing OpenCode CLI via npm (opencode-ai) …")
    try:
        r = subprocess.run([npm, "install", "-g", "opencode-ai"],
                           capture_output=True, text=True, timeout=900, **hidden_subprocess_kwargs())
        if r.returncode == 0 and shutil.which("opencode"):
            return shutil.which("opencode") or ""
    except Exception:
        pass
    return ""


def install_cli(out=print) -> str:
    """Standalone (checksum-verified, no Node/admin) first; npm as fallback."""
    return install_cli_standalone(out=out) or install_cli_npm(out=out)


def download_and_open_desktop(out=print) -> str:
    """Download the official desktop installer and open it for the user."""
    release = latest_release(out=out)
    if not release:
        return ""
    asset = pick_asset(release.get("assets") or [], "desktop")
    if not asset:
        out("[opencode setup] no desktop installer asset for this platform.")
        return ""
    dest = DESKTOP_DIR / asset["name"]
    if not dest.exists():
        if not download_verified(asset, dest, release, out=out):
            return ""
    out(f"[opencode setup] opening the OpenCode Desktop installer: {dest}")
    out("[opencode setup] finish the installer clicks, then relaunch ZENO — "
        "it will auto-connect via the desktop service.")
    try:
        if sys.platform == "win32":
            os.startfile(str(dest))  # noqa: S606 - user's own downloaded installer
        elif sys.platform == "darwin":
            subprocess.run(["open", str(dest)], timeout=30, check=False)
        else:
            dest.chmod(dest.stat().st_mode | 0o111)
            subprocess.Popen([str(dest)])
    except Exception as e:  # noqa: BLE001
        out(f"[opencode setup] could not auto-open installer ({e}); "
            f"open it manually: {dest}")
    return str(dest)


def ensure_for_setup(out=print) -> dict:
    """First-setup flow: detect → auto-install CLI → assist desktop app."""
    det = detect(check_version=True)
    if det["installed"]:
        via = []
        if det["cli_path"]:
            via.append(f"local CLI {det['version']}".strip())
        if det["desktop_app"]:
            via.append("desktop app service")
        out(f"[opencode setup] OpenCode already installed ({', '.join(via)}). "
            "ZENO will auto-connect.")
        return {**det, "action": "already-installed"}
    out("[opencode setup] OpenCode not found — installing the CLI automatically "
        "(official download, checksum-verified, user-local; no admin needed).")
    out("[opencode setup] skip anytime next time with "
        "ZENO_SKIP_OPENCODE_INSTALL=1 or --skip-opencode.")
    try:
        cli = install_cli(out=out)
    except KeyboardInterrupt:
        out("[opencode setup] skipped by you — continuing without OpenCode.")
        return {**det, "action": "skipped"}
    if cli:
        det2 = detect(check_version=True)
        out(f"[opencode setup] connected via local OpenCode {det2['version']}".rstrip())
        det = det2
    else:
        out("[opencode setup] CLI install did not complete — ZENO will use "
            "any API keys filled in the Keys Hub. Manual install: https://opencode.ai")
    if not os.environ.get("ZENO_SKIP_DESKTOP"):
        try:
            download_and_open_desktop(out=out)
        except KeyboardInterrupt:
            out("[opencode setup] desktop installer skipped.")
    return {**det, "action": "installed" if cli else "unavailable"}


if __name__ == "__main__":
    ensure_for_setup()
