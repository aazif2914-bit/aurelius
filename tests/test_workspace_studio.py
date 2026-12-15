import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from zeno.brain import Brain
from zeno.desktop import DesktopWindows
from zeno.kasa_devices import local_address
from zeno.memory import Memory
from zeno.studio import operate, parse_sequence, summary


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.memory = Memory(Path(temp.name) / "workspace.db")
        self.addCleanup(self.memory.close)
        self.brain = Brain(self.memory)

    def test_project_listing_and_unlink_preserve_the_folder(self):
        project = operate(self.memory, "project", {"name": "Lantern"})["item"]
        folder = Path(project["value"])
        (folder / "notes.txt").write_text("demo", encoding="utf-8")
        result = operate(self.memory, "project-files", {"id": project["id"]})
        self.assertEqual(result["files"], [{"name": "notes.txt", "directory": False}])
        operate(self.memory, "remove", {"kind": "project", "id": project["id"]})
        self.assertTrue(folder.exists())

    def test_sequence_runs_reviewed_snapshot_and_stops_at_failure(self):
        item = operate(self.memory, "sequence", {
            "name": "Office", "value": "open app notepad\nopen site https://example.com\nopen app paint",
        })["item"]
        with patch("zeno.workstation.open_app", return_value={"ok": True, "detail": "Opened"}) as app, \
             patch("zeno.workstation.open_url", return_value={"ok": False, "detail": "Browser closed"}):
            pending = self.brain.handle("workspace sequence " + item["id"])
            app.assert_not_called()
            self.assertTrue(self.memory.decide(pending.approval_id, True))
            reply = self.brain._execute_approved(pending.approval_id)
            self.assertEqual(reply.status, "partial")
            app.assert_called_once_with("notepad")
        self.assertEqual(self.memory.get_approval(pending.approval_id)["status"], "partial")

    def test_schedule_replaces_existing_time_and_disappears_on_remove(self):
        item = operate(self.memory, "template", {"id": "scratchpad"})["item"]
        operate(self.memory, "sequence-schedule", {"id": item["id"], "value": "09:15"})
        operate(self.memory, "sequence-schedule", {"id": item["id"], "value": "12:30"})
        self.assertEqual(summary(self.memory)["sequence_times"], {item["id"]: "12:30"})
        operate(self.memory, "remove", {"kind": "sequence", "id": item["id"]})
        self.assertEqual(summary(self.memory)["sequence_times"], {})

    def test_clipboard_and_pack_guardrails(self):
        with patch("zeno.workstation.clipboard_get", return_value="A saved note"):
            clip = operate(self.memory, "clip-save", {})["item"]
        with patch("zeno.workstation.clipboard_set", return_value=True) as copy:
            operate(self.memory, "clip-copy", {"id": clip["id"]})
            copy.assert_called_once_with("A saved note")
        with patch("zeno.workstation.clipboard_get", return_value="012345"), self.assertRaises(ValueError):
            operate(self.memory, "clip-save", {})
        with self.assertRaises(ValueError):
            parse_sequence("open site file:///C:/notes.txt")
        with self.assertRaises(ValueError):
            local_address("127.0.0.1")
        imported = operate(self.memory, "pack-import", {"value": json.dumps({
            "format": "zeno-sequence-v1", "name": "Notes", "steps": ["open app notepad"],
        })})
        self.assertEqual(imported["item"]["value"], "open app notepad")

    def test_native_dock_is_one_window_on_top(self):
        webview = MagicMock()
        windows = DesktopWindows(webview, "http://127.0.0.1:7921/")
        self.assertTrue(windows.show_compact())
        self.assertTrue(windows.show_compact())
        webview.create_window.assert_called_once()
        self.assertTrue(webview.create_window.call_args.kwargs["on_top"])
        self.assertTrue(webview.create_window.call_args.args[1].endswith("#dock"))
        webview.create_window.return_value.show.assert_called_once()
