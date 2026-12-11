"""Tests: OpenCode asset picking/detection, autostart registration, brain commands."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aurelius import autostart, opencode_setup


def _assets(*names):
    return [{"name": n, "size": 1000, "browser_download_url": f"https://x/{n}"}
            for n in names]


class TestPickAsset(unittest.TestCase):
    ASSETS = _assets(
        "opencode-windows-x64.zip", "opencode-windows-arm64.zip",
        "opencode-desktop-win-x64.exe", "opencode-desktop-win-arm64.exe",
        "opencode-darwin-arm64.zip", "opencode-darwin-x64.zip",
        "opencode-desktop-mac-arm64.dmg", "opencode-desktop-mac-x64.dmg",
        "opencode-linux-x64-musl.tar.gz", "opencode-linux-arm64.tar.gz",
        "opencode-desktop-linux-x86_64.AppImage",
        "opencode-desktop-linux-arm64.AppImage", "SHA256SUMS")

    def test_windows_cli_and_desktop(self):
        self.assertEqual(
            opencode_setup.pick_asset(self.ASSETS, "cli", "win32", "AMD64")["name"],
            "opencode-windows-x64.zip")
        self.assertEqual(
            opencode_setup.pick_asset(self.ASSETS, "desktop", "win32", "AMD64")["name"],
            "opencode-desktop-win-x64.exe")

    def test_windows_arm(self):
        self.assertEqual(
            opencode_setup.pick_asset(self.ASSETS, "cli", "win32", "ARM64")["name"],
            "opencode-windows-arm64.zip")

    def test_macos(self):
        self.assertEqual(
            opencode_setup.pick_asset(self.ASSETS, "cli", "darwin", "arm64")["name"],
            "opencode-darwin-arm64.zip")
        self.assertEqual(
            opencode_setup.pick_asset(self.ASSETS, "desktop", "darwin", "x86_64")["name"],
            "opencode-desktop-mac-x64.dmg")

    def test_linux(self):
        self.assertEqual(
            opencode_setup.pick_asset(self.ASSETS, "cli", "linux", "x86_64")["name"],
            "opencode-linux-x64-musl.tar.gz")
        self.assertEqual(
            opencode_setup.pick_asset(self.ASSETS, "desktop", "linux", "aarch64")["name"],
            "opencode-desktop-linux-arm64.AppImage")

    def test_missing_returns_none(self):
        self.assertIsNone(opencode_setup.pick_asset([], "cli", "win32", "AMD64"))


class TestDetect(unittest.TestCase):
    def test_detect_finds_tools_binary(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            tools = Path(td)
            name = opencode_setup.cli_binary_name()
            (tools / name).write_text("")
            with mock.patch.object(opencode_setup, "CLI_DIR", tools), \
                 mock.patch("shutil.which", return_value=None):
                det = opencode_setup.detect()
            self.assertTrue(det["installed"])
            self.assertTrue(det["cli_path"].endswith(name))


class TestAutostartPaths(unittest.TestCase):
    def test_windows_path(self):
        p = autostart.autostart_path("win32", home=Path("C:/Users/x"),
                                     appdata="C:/Users/x/AppData/Roaming")
        self.assertTrue(str(p).endswith("Startup\\AURELIUS.bat")
                        or str(p).endswith("Startup/AURELIUS.bat"))

    def test_macos_and_linux_paths(self):
        mac = autostart.autostart_path("darwin", home=Path("/Users/x"))
        self.assertTrue(str(mac).replace("\\", "/")
                        .endswith("LaunchAgents/com.aurelius.agent.plist"))
        lin = autostart.autostart_path("linux", home=Path("/home/x"))
        self.assertTrue(str(lin).replace("\\", "/")
                        .endswith("systemd/user/aurelius.service"))

    def test_enable_disable_in_temp_startup(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            fake_path = Path(td) / "Startup" / "AURELIUS.bat"
            cfgdir = Path(td) / "config"
            with mock.patch.object(autostart, "autostart_path", return_value=fake_path), \
                 mock.patch.object(autostart, "CONFIG_DIR", cfgdir), \
                 mock.patch.object(autostart.sys, "platform", "win32"):
                ok, _ = autostart.set_autostart(True, out=lambda *a: None)
                self.assertTrue(ok)
                self.assertTrue(fake_path.exists())
                self.assertIn("service", fake_path.read_text(encoding="utf-8"))
                self.assertTrue(autostart._setting_enabled())
                ok, _ = autostart.set_autostart(False, out=lambda *a: None)
                self.assertFalse(fake_path.exists())
                self.assertFalse(autostart._setting_enabled())


class TestBrainAutostartCommands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        from aurelius.brain import Brain
        from aurelius.memory import Memory
        self.brain = Brain(Memory(Path(self.tmp.name) / "a.db"))

    def tearDown(self):
        self.brain.memory.close()
        self.tmp.cleanup()

    def test_autostart_on_off_status(self):
        with mock.patch("aurelius.autostart.set_autostart",
                        return_value=(True, "registered")) as m:
            # brain imports set_autostart from .autostart at call time; patch source module fn
            out = self.brain.handle("autostart on")
            self.assertIn("registered", out)
            m.assert_called_once()
        with mock.patch("aurelius.autostart.status",
                        return_value={"registered": True, "platform": "win32",
                                      "path": "x"}):
            out = self.brain.handle("autostart status")
            self.assertIn("ON", out)


if __name__ == "__main__":
    unittest.main()
