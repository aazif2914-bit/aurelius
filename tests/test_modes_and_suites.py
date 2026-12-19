"""Tests for workspace role modes, CRM, trading journal/risk, school/student suites, backup, and API."""
from __future__ import annotations

import json
import tempfile
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

from zeno import config
from zeno.backup import create_backup, export_report_markdown, list_backups, restore_backup
from zeno.brain import Brain
from zeno.chat_tools import execute_tool_call
from zeno.dashboard import serve_async
from zeno.memory import Memory
from zeno.modes import active_mode_id, parse_mode_command, set_active_mode
from zeno.suites import (
    WorkspaceSuite,
    attendance_summary,
    draft_circular,
    draft_lesson_plan,
    parse_cards_from_text,
    position_size,
)


class ModeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        cfg_patch = mock.patch.object(config, "CONFIG_DIR", Path(self.tmp.name) / "config")
        cfg_patch.start()
        self.addCleanup(cfg_patch.stop)

    def test_parse_natural_mode_switches(self):
        self.assertEqual(parse_mode_command("zeno business mode"), "business")
        self.assertEqual(parse_mode_command("Hey Zeno, switch to trading mode!"), "trader")
        self.assertEqual(parse_mode_command("school mode"), "school")
        self.assertEqual(parse_mode_command("student mode"), "student")
        self.assertEqual(parse_mode_command("exit mode"), "default")
        self.assertIsNone(parse_mode_command("tell me about business strategy"))

    def test_mode_persists_and_guides_brain_chat(self):
        mem = Memory(Path(self.tmp.name) / "zeno.db")
        self.addCleanup(mem.close)
        brain = Brain(mem)
        out = brain.handle("zeno business mode")
        self.assertIn("Business mode is active", out)
        self.assertEqual(active_mode_id(), "business")
        with mock.patch("zeno.brain.call_brain", return_value={"content": "Focus on margin."}) as cb:
            brain.chat("How should I grow revenue?")
        self.assertIn("BUSINESS & FOUNDER OPS", cb.call_args.kwargs["system"])
        # School mode seeds school pack cleanly
        brain.handle("school mode")
        self.assertTrue(brain.second_brain.recall("circular checklist", domain="admin"))


class SuiteUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.suite = WorkspaceSuite(Path(self.tmp.name) / "suite.sqlite3")

    def test_crm_pipeline(self):
        did = self.suite.deal_add("Pilot Deal", "Apex School", 2500, "2026-01-01", "Send proposal")
        self.assertEqual(self.suite.deal_summary()["open_value"], 2500.0)
        self.assertEqual(len(self.suite.deal_due(today="2026-12-19")), 1)
        self.assertTrue(self.suite.deal_update_stage(did, "won"))
        self.assertEqual(self.suite.deal_summary()["won_value"], 2500.0)
        self.assertEqual(self.suite.deal_summary()["open_value"], 0.0)

    def test_position_size_and_trade_journal(self):
        sized = position_size(10000, 1.0, 100, 95, target=115)
        self.assertTrue(sized["ok"])
        self.assertEqual(sized["risk_amount"], 100.0)
        self.assertEqual(sized["units"], 20.0)
        self.assertEqual(sized["risk_reward"], 3.0)
        self.assertFalse(position_size(10000, 1.0, 100, 100)["ok"])

        tid = self.suite.journal_log("BTC", "long", 100, 95, 2, target=115, strategy="ORB")
        closed = self.suite.journal_close(tid, 110)
        self.assertEqual(closed["pnl"], 20.0)
        tid2 = self.suite.journal_log("ETH", "short", 50, 55, 2)
        self.suite.journal_close(tid2, 55)
        stats = self.suite.journal_stats()
        self.assertEqual(stats["win_rate_pct"], 50.0)
        self.assertEqual(stats["net_pnl"], 10.0)
        self.assertEqual(stats["profit_factor"], 2.0)

    def test_school_circular_lesson_and_attendance(self):
        circ = draft_circular("Science Fair", "All Parents", "Held Friday at 10 AM.")
        nid = self.suite.notice_save("circular", "Science Fair", "All Parents", circ)
        self.assertTrue(self.suite.notice_set_status(nid, "approved"))
        self.assertEqual(self.suite.notice_list()[0]["status"], "approved")
        plan = draft_lesson_plan("Physics", "Kinematics", "10", 45)
        self.assertIn("45 minutes", plan)
        att = attendance_summary("Alice,P\nBob,A\nCara,L\nDan,P")
        self.assertTrue(att["ok"])
        self.assertEqual((att["present"], att["absent"], att["late"]), (2, 1, 1))
        self.assertEqual(att["absent_names"], ["Bob"])

    def test_student_flashcards_leitner_and_assignments(self):
        cid = self.suite.card_add("Chemistry", "Symbol for Gold?", "Au")
        self.assertEqual(len(self.suite.card_due(now=10000000000.0)), 1)
        up = self.suite.card_review(cid, True, now=1000.0)
        self.assertEqual(up["box"], 2)
        self.assertGreater(up["next_review_at"], 1000.0 + 2 * 86400)
        down = self.suite.card_review(cid, False, now=2000.0)
        self.assertEqual(down["box"], 1)
        pairs = parse_cards_from_text("Q: What is force?\nA: Mass times acceleration.\nInertia: Resistance to motion change.")
        self.assertEqual(len(pairs), 2)
        aid = self.suite.assignment_add("Math", "Calculus Mock Exam", "2026-12-25", "high")
        self.assertEqual(len(self.suite.assignment_list()), 1)
        self.assertTrue(self.suite.assignment_done(aid))
        self.assertEqual(len(self.suite.assignment_list()), 0)


class BackupAndReportTests(unittest.TestCase):
    def test_backup_restore_and_path_traversal_blocked(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            data_dir = Path(td)
            mem = Memory(data_dir / "zeno.db")
            mem.remember("Keep this note", source="boss")
            mem.close()
            brain_mem = Memory(data_dir / "zeno.db")
            brain = Brain(brain_mem)
            brain.second_brain.save("trading", "Saved Rule", "Risk 1% max.")
            brain.suite.deal_add("Test Co", "Test", 500)
            brain_mem.close()

            bk = create_backup(data_dir)
            self.assertTrue(bk["ok"])
            self.assertIn("zeno.db", bk["files"])
            self.assertIn("domain_brain.sqlite3", bk["files"])
            self.assertIn("workspace_suite.sqlite3", bk["files"])
            self.assertEqual(len(list_backups(data_dir)), 1)

            # Reject traversal filename
            self.assertFalse(restore_backup("../evil.zip", data_dir)["ok"])

            # Reject archive with unexpected file
            bad = data_dir / "backups" / "bad.zip"
            with zipfile.ZipFile(bad, "w") as zf:
                zf.writestr("manifest.json", json.dumps({"format": "zeno-backup-v1"}))
                zf.writestr("../../evil.txt", "nope")
            self.assertFalse(restore_backup("bad.zip", data_dir)["ok"])

            # Restore genuine archive cleanly
            (data_dir / "domain_brain.sqlite3").unlink()
            res = restore_backup(bk["name"], data_dir)
            self.assertTrue(res["ok"])
            self.assertTrue((data_dir / "domain_brain.sqlite3").is_file())

    def test_report_export_writes_markdown(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            res = export_report_markdown("Weekly Business", "- Revenue steady.", out_dir=Path(td))
            self.assertTrue(res["ok"])
            self.assertIn("Weekly Business", Path(res["path"]).read_text(encoding="utf-8"))


class ToolsAndDashboardApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        cfg_patch = mock.patch.object(config, "CONFIG_DIR", Path(self.tmp.name) / "config")
        cfg_patch.start()
        self.addCleanup(cfg_patch.stop)
        self.mem = Memory(Path(self.tmp.name) / "zeno.db")
        self.addCleanup(self.mem.close)
        self.brain = Brain(self.mem)

    def test_suite_chat_tools(self):
        self.assertIn("Business mode", execute_tool_call(self.brain, "switch_mode", {"mode": "business"}))
        self.assertIn("Deal #", execute_tool_call(self.brain, "crm_add_deal", {"name": "School A", "value": 1200}))
        self.assertIn("1200", execute_tool_call(self.brain, "crm_pipeline", {}))
        self.assertIn("Long size", execute_tool_call(self.brain, "position_size", {"account": 5000, "risk_pct": 1, "entry": 50, "stop": 45, "target": 60}))
        self.assertIn("Saved draft circular", execute_tool_call(self.brain, "school_draft", {"kind": "circular", "title": "Holiday", "audience": "All", "body": "Closed Monday."}))
        self.assertIn("Flashcard #", execute_tool_call(self.brain, "study_cards", {"action": "add", "subject": "Bio", "question": "Powerhouse?", "answer": "Mitochondria"}))
        self.assertIn("Report saved", execute_tool_call(self.brain, "export_report", {"section": "business"}))

    def test_dashboard_endpoints_require_token_and_work(self):
        server = serve_async(self.brain, port=0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        html = urllib.request.urlopen(base + "/").read().decode("utf-8")
        self.assertIn('id="view-modes"', html)
        marker = 'name="zeno-token" content="'
        token = html.split(marker, 1)[1].split('"', 1)[0]

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(base + "/api/mode")
        self.assertEqual(ctx.exception.code, 401)

        req = urllib.request.Request(
            base + "/api/mode",
            data=json.dumps({"mode": "trader"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Zeno-Token": token},
            method="POST",
        )
        res = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
        self.assertEqual(res["active"], "trader")

        sreq = urllib.request.Request(base + "/api/suite", headers={"X-Zeno-Token": token})
        suite_data = json.loads(urllib.request.urlopen(sreq).read().decode("utf-8"))
        self.assertEqual(suite_data["mode"], "trader")


if __name__ == "__main__":
    unittest.main()
