import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from zeno.desktop import DesktopWindows
from zeno.memory import Memory
from zeno.studio import operate
from zeno.workspace_sync import merge, snapshot, valid_envelope


class ExpansionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.memory = Memory(self.root / "workspace.db")
        self.addCleanup(self.memory.close)

    def test_sync_excludes_sensitive_and_local_items_and_preserves_conflicts(self):
        sender, target = self.memory, Memory(self.root / "another.db")
        self.addCleanup(target.close)
        operate(sender, "sequence", {"name": "Setup", "value": "open app notepad"})
        operate(sender, "alias", {"name": "Editor", "value": "notepad"})
        sender.save_workspace_item("clip", "Private", "do not export")
        sender.save_workspace_item("project", "Project", str(self.root))
        sender.save_companion_detail("name", "Mira")
        data = snapshot(sender, False)
        self.assertEqual({item["kind"] for item in data["items"]}, {"sequence", "alias"})
        self.assertEqual(data["profile"], [])
        operate(target, "alias", {"name": "Editor", "value": "code"})
        self.assertEqual(merge(target, snapshot(sender, True)), {"added": 2, "skipped": 1})
        self.assertEqual(target.resolve_app_alias("Editor"), "code")
        self.assertIn("Mira", target.companion_details()[0]["text"])
        self.assertEqual(merge(target, data), {"added": 0, "skipped": 2})
        with self.assertRaises(ValueError):
            merge(target, {"format":"zeno-sync-v1", "items":[{"kind":"plugin"}], "profile":[]})

    def test_sync_file_roundtrip_and_filename_allowlist(self):
        from base64 import b64encode
        folder = str(self.root)
        packet = {"version":1, "salt":b64encode(b"a"*16).decode(),
                  "iv":b64encode(b"b"*12).decode(), "ciphertext":b64encode(b"c"*17).decode()}
        self.assertEqual(valid_envelope(packet), packet)
        item = operate(self.memory, "sync/write", {"folder":folder, "envelope":packet})
        self.assertEqual(operate(self.memory, "sync/read", {"folder":folder, **item}), packet)
        with self.assertRaises(ValueError):
            operate(self.memory, "sync/read", {"folder":folder, "name":"../workspace.db"})

    def test_plugin_is_approval_gated_and_changed_source_is_rejected(self):
        from zeno.brain import Brain
        plugin = self.root / "tool.py"
        plugin.write_text("print('first')", encoding="utf-8")
        item = operate(self.memory, "plugin-install", {"name":"Utility","path":str(plugin)})["item"]
        result = operate(self.memory, "plugin-run", {"id":item["id"]})
        plugin.write_text("print('second')", encoding="utf-8")
        self.memory.decide(result["approval_id"], True)
        with patch("zeno.workspace_plugins.subprocess.run") as run:
            outcome = Brain(self.memory)._execute_approved(result["approval_id"])
        run.assert_not_called()
        self.assertEqual(outcome.status, "failed")
        self.assertIn("changed after review", outcome)
        second = operate(self.memory, "plugin-run", {"id":item["id"]})
        self.memory.decide(second["approval_id"], True)
        self.assertEqual(Brain(self.memory)._execute_approved(second["approval_id"]).status, "done")

    def test_overlay_and_cursor_gate(self):
        from unittest.mock import MagicMock
        webview = MagicMock()
        windows = DesktopWindows(webview, "http://127.0.0.1:5000/")
        self.assertTrue(windows.show_overlay())
        self.assertTrue(windows.show_overlay())
        webview.create_window.assert_called_once()
        self.assertTrue(webview.create_window.call_args.args[1].endswith("#overlay"))
        self.assertFalse(windows.move_cursor(-1, .5))
