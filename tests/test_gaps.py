"""Brahma-gap features implemented natively in ZENO: skills crucible,
self-heal, circuit advisor, office generators, Spotify, smart home, routes,
Windows depth, clipboard/calendar, converse loop, MCP, Discord, updater."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from zeno import skills as skills_mod
from zeno.circuit import advise
from zeno.ears import converse_loop
from zeno.heal import analyze_failures, heal_status_text, propose_repairs
from zeno.memory import Memory
from zeno.workstation import (add_event, clipboard_report, freeze_process,
                              list_events, set_brightness, set_theme, wifi_set)


class SkillCrucibleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.temp.name)
        self.patches = [
            patch.object(skills_mod, "SKILLS_DIR", root / "skills"),
            patch.object(skills_mod, "REGISTRY_FILE", root / "skills" / "registry.json"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.temp.cleanup()

    def test_skill_draft_requires_an_approval_for_its_exact_contents(self):
        code = "def run(query):\n    return 'echo:' + (query or '')\n"
        r = skills_mod.forge_skill("Echo Tool", "echoes the query",
                                   generate=lambda name, desc: code)
        self.assertTrue(r["ok"], r)
        self.assertEqual(skills_mod.list_skills()[0]["name"], "echo_tool")
        self.assertFalse(skills_mod.run_skill("echo_tool", "hello")["ok"])
        approved = skills_mod.draft_for_review("echo_tool")
        out = skills_mod.run_skill("echo_tool", "hello", approved_digest=approved["digest"])
        self.assertTrue(out["ok"])
        self.assertEqual(out["output"], "echo:hello")

    def test_forge_rejects_broken_code(self):
        r = skills_mod.forge_skill("Broken", "nope",
                                   generate=lambda name, desc: "def run(:\n  broken")
        self.assertFalse(r["ok"])
        self.assertEqual(skills_mod.list_skills(), [])


class HealTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.memory = Memory(Path(self.temp.name) / "heal.db")

    def tearDown(self):
        self.memory.close()
        self.temp.cleanup()

    def test_analyze_and_status(self):
        for _ in range(3):
            self.memory.audit("zeno", "chat_failed", "provider down")
        groups = analyze_failures(self.memory)
        self.assertEqual(groups[0]["count"], 3)
        self.assertIn("chat_failed", heal_status_text(self.memory))

    def test_propose_repairs_stays_pending_with_auto_build_enabled(self):
        self.memory.audit("zeno", "chat_failed", "provider down")
        brain = Mock(memory=self.memory)
        brain.handle.return_value = "repair done"
        with patch("zeno.config.autonomy_allows", return_value=True):
            out = propose_repairs(brain)
        self.assertEqual(out.status, "waiting_approval")
        self.assertEqual(self.memory.pending_approvals()[0]["kind"], "dev_task")
        brain.handle.assert_not_called()


class CircuitTests(unittest.TestCase):
    def test_dht11_uno_wiring_and_sketch(self):
        r = advise("how to connect DHT11 to Arduino Uno")
        self.assertTrue(r["ok"])
        self.assertTrue(any(w["from"] == "DATA" for w in r["wiring"]))
        self.assertIn("DHTPIN", r["sketch"])

    def test_unknown_component(self):
        self.assertFalse(advise("flux capacitor please")["ok"])


class OfficeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        import zeno.office as office
        self.office = office
        self.patch = patch.object(office, "OFFICE_DIR", Path(self.temp.name) / "office")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    @unittest.skipUnless(importlib.util.find_spec("docx"), "python-docx optional")
    def test_docx_and_pdf(self):
        r = self.office.make_docx("Report", ["hello world"])
        self.assertTrue(r["ok"], r)
        self.assertTrue(Path(r["path"]).stat().st_size > 0)

    @unittest.skipUnless(importlib.util.find_spec("openpyxl"), "openpyxl optional")
    def test_xlsx(self):
        r = self.office.make_xlsx("Budget", [["a", "b"], ["1", "2"]])
        self.assertTrue(r["ok"], r)
        self.assertTrue(Path(r["path"]).exists())

    @unittest.skipUnless(importlib.util.find_spec("pptx"), "python-pptx optional")
    def test_pptx(self):
        r = self.office.make_pptx("Deck", ["one", "two"])
        self.assertTrue(r["ok"], r)
        self.assertTrue(Path(r["path"]).exists())

    @unittest.skipUnless(importlib.util.find_spec("reportlab"), "reportlab optional")
    def test_pdf(self):
        r = self.office.make_pdf("Note", ["line one", "line two"])
        self.assertTrue(r["ok"], r)
        self.assertTrue(Path(r["path"]).stat().st_size > 0)


class SpotifySmartHomeRouteTests(unittest.TestCase):
    def test_spotify_search_and_play(self):
        from zeno import spotify

        resp = Mock(status_code=200)
        resp.json.return_value = {"tracks": {"items": [
            {"name": "Song", "uri": "spotify:track:1", "artists": [{"name": "Artist"}]}]}}
        with patch.object(spotify, "_cfg", return_value={"access_token": "tok", "client_id": "", "client_secret": ""}), \
             patch("zeno.spotify.requests.get", return_value=resp) as get, \
             patch("zeno.spotify.requests.put", return_value=Mock(status_code=204)):
            found = spotify.search_tracks("song")
            played = spotify.play_uri("spotify:track:1")
        self.assertEqual(found["tracks"][0]["name"], "Song")
        self.assertTrue(played["ok"])

    def test_smarthome_list_and_service(self):
        from zeno import smarthome

        cfg = {"base_url": "http://ha.local:8123", "token": "t"}
        states = Mock(status_code=200)
        states.json.return_value = [
            {"entity_id": "light.kitchen", "state": "off", "attributes": {"friendly_name": "Kitchen"}},
            {"entity_id": "sensor.temp", "state": "21", "attributes": {}}]
        with patch.object(smarthome, "_cfg", return_value=cfg), \
             patch("zeno.smarthome.requests.get", return_value=states), \
             patch("zeno.smarthome.requests.post", return_value=Mock(status_code=200)) as post:
            listed = smarthome.list_entities()
            called = smarthome.call_service("light.kitchen", "on")
        self.assertEqual(listed["entities"][0]["entity_id"], "light.kitchen")
        self.assertTrue(called["ok"])
        self.assertIn("turn_on", post.call_args.args[0])

    def test_route_great_circle(self):
        from zeno import geo

        places = {
            "A": {"ok": True, "name": "A", "lat": 0.0, "lon": 0.0},
            "B": {"ok": True, "name": "B", "lat": 0.0, "lon": 1.0},
        }
        with patch.object(geo, "geocode", side_effect=lambda q: places[q]):
            r = geo.route("A", "B")
        self.assertTrue(r["ok"])
        self.assertTrue(110 < r["straight_km"] < 113)


class WorkstationGapTests(unittest.TestCase):
    def test_clipboard_report_flags_secrets(self):
        r = clipboard_report("api_key=supersecret123456\nhello")
        self.assertTrue(r["secret_like"])
        self.assertNotIn("supersecret123456", r["summary"])
        self.assertTrue(clipboard_report('{"a": 1}')["is_json"])

    def test_calendar_roundtrip(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            import zeno.workstation as ws

            with patch.object(ws, "CALENDAR_FILE", Path(td) / "cal.json"):
                self.assertTrue(add_event("Dentist", 3600)["ok"])
                events = list_events()
                self.assertEqual(events[0]["title"], "Dentist")

    def test_converse_loop_turns_and_speaks(self):
        brain = Mock()
        brain.voice_on = True
        brain.voice_profile = None
        brain.handle.return_value = "hi boss"
        spoken = []
        answers = iter([
            {"ok": True, "text": "briefing"},
            {"ok": True, "text": "exit"},
        ])
        r = converse_loop(brain, max_turns=5, listen_fn=lambda timeout_s=10: next(answers),
                          speak_fn=spoken.append)
        self.assertEqual(r["turns"], 1)
        self.assertEqual(spoken, ["hi boss"])

    @unittest.skipUnless(sys.platform == "win32", "Windows-only controls")
    def test_freeze_brightness_wifi_theme(self):
        with patch("zeno.workstation.list_processes",
                   return_value=[{"pid": 4242, "name": "notepad.exe"}]), \
             patch("zeno.workstation._suspend_pid", return_value=True), \
             patch("zeno.workstation._resume_pid", return_value=True):
            self.assertTrue(freeze_process("notepad")["ok"])
        done = Mock(returncode=0, stdout="ok", stderr="")
        with patch("zeno.workstation.subprocess.run", return_value=done):
            self.assertTrue(set_brightness(50)["ok"])
            self.assertTrue(wifi_set(False)["ok"])
        with patch("winreg.CreateKey"), patch("winreg.SetValueEx") as set_value, \
             patch("winreg.CloseKey"), patch("ctypes.windll.user32.SendMessageTimeoutW"):
            self.assertTrue(set_theme(True)["ok"])
        self.assertEqual(set_value.call_count, 2)


class McpDiscordUpdaterTests(unittest.TestCase):
    def test_mcp_stdio_roundtrip(self):
        from zeno import mcp_client

        script = (
            "import sys,json\n"
            "for line in sys.stdin:\n"
            " d=json.loads(line)\n"
            " if d.get('method')=='initialize':\n"
            "  print(json.dumps({'jsonrpc':'2.0','id':d['id'],'result':{}}),flush=True)\n"
            " elif d.get('method')=='tools/list':\n"
            "  print(json.dumps({'jsonrpc':'2.0','id':d['id'],'result':{'tools':[{'name':'echo','description':'echoes'}]}}),flush=True)\n"
            " elif d.get('method')=='tools/call':\n"
            "  print(json.dumps({'jsonrpc':'2.0','id':d['id'],'result':{'content':[{'type':'text','text':'hi'}]}}),flush=True)\n"
        )
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            srv = Path(td) / "srv.py"
            srv.write_text(script, encoding="utf-8")
            settings = {"mcp_servers": [{"name": "fake", "command": sys.executable, "args": [str(srv)]}]}
            with patch.object(mcp_client, "load_settings", return_value=settings):
                tools = mcp_client.with_server("fake", lambda c: c.list_tools())
                called = mcp_client.with_server("fake", lambda c: c.call_tool("echo", {"x": 1}))
        self.assertTrue(tools["ok"], tools)
        self.assertEqual(tools["result"][0]["name"], "echo")
        self.assertTrue(called["ok"], called)

    def test_discord_status_shape(self):
        from zeno.discord_bot import discord_status

        with patch("zeno.discord_bot._token", return_value=""):
            st = discord_status()
        self.assertIn("installed", st)
        self.assertFalse(st["configured"])

    def test_updater_check(self):
        from zeno import updater

        resp = Mock(status_code=200)
        resp.json.return_value = {"sha": "abcdef1234567890",
                                  "commit": {"message": "new thing\nbody",
                                             "committer": {"date": "2026-12-13"}}}
        resp.raise_for_status.return_value = None
        with patch("zeno.updater.requests.get", return_value=resp):
            r = updater.check_latest()
        self.assertTrue(r["ok"])
        self.assertEqual(r["sha"], "abcdef123456")
        self.assertEqual(r["message"], "new thing")


if __name__ == "__main__":
    unittest.main()
