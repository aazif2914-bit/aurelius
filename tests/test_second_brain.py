"""Tests for the linked Second Brain, expanded tools, and voice-mode tool calling."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from zeno.brain import Brain
from zeno.chat_tools import CHAT_TOOLS, execute_tool_call, needs_tool_support
from zeno.memory import Memory
from zeno.second_brain import SecondBrain
from zeno.speech_stream import current_speech


class SecondBrainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.sb = SecondBrain(Path(self.tmp.name) / "domain_brain.sqlite3", seed=False)
        self.addCleanup(self.sb.close)

    def test_save_recall_link_and_delete(self):
        a = self.sb.save(
            "trading",
            "Opening Range Breakout",
            "Wait for 15-min range, enter on volume break, risk 1% per trade.",
            kind="strategy",
            tags="orb,intraday,risk",
        )
        b = self.sb.save(
            "marketing",
            "Short-form Hook Test",
            "Test 3 hooks in the first 2 seconds and track CTR.",
            kind="playbook",
            tags="hooks,reels,ctr",
        )
        self.assertTrue(self.sb.link(a, b, "funds"))
        self.assertEqual(self.sb.neighbors(a)[0]["title"], "Short-form Hook Test")
        hits = self.sb.recall("Opening Range risk", domain="trading")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["id"], a)
        self.assertEqual(self.sb.stats()["total"], 2)
        self.assertEqual(self.sb.stats()["links"], 1)
        exported = self.sb.export_all()
        self.assertEqual(exported["format"], "zeno-second-brain-v1")
        self.assertEqual(len(exported["entries"]), 2)
        self.assertTrue(self.sb.delete(a))
        self.assertIsNone(self.sb.get(a))
        self.assertEqual(self.sb.stats()["links"], 0)

    def test_seed_defaults_is_idempotent(self):
        first = self.sb.seed_defaults()
        self.assertEqual(first, 4)
        self.assertEqual(self.sb.seed_defaults(), 0)
        by_domain = self.sb.stats()["by_domain"]
        self.assertIn("trading", by_domain)
        self.assertIn("ecommerce", by_domain)
        self.assertIn("marketing", by_domain)
        self.assertIn("business", by_domain)

    def test_context_for_only_triggers_on_domain_queries(self):
        self.sb.seed_defaults()
        self.assertEqual(self.sb.context_for("good morning how are you"), [])
        hits = self.sb.context_for("Check my trading risk management checklist")
        self.assertTrue(hits)
        self.assertTrue(all(h["source"].startswith("second-brain:") for h in hits))

    def test_ingest_markdown_file(self):
        note = Path(self.tmp.name) / "ecom_notes.md"
        note.write_text("Focus on >= 55% gross margin and bundle upsells.", encoding="utf-8")
        res = self.sb.ingest_file("ecommerce", note, kind="playbook")
        self.assertTrue(res["ok"])
        self.assertEqual(res["domain"], "ecommerce")
        hits = self.sb.recall("gross margin bundle", domain="ecommerce")
        self.assertTrue(hits)


class BrainSecondBrainAndToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.mem = Memory(Path(self.tmp.name) / "zeno.db")
        self.addCleanup(self.mem.close)
        self.brain = Brain(self.mem)
        self.addCleanup(self.brain.second_brain.close)

    def test_expanded_tools_registered_and_detected(self):
        names = {t["name"] for t in CHAT_TOOLS}
        for required in (
            "brain2_recall", "brain2_save", "list_windows", "desktop_control",
            "home_devices", "home_control", "market_quote", "paper_backtest", "profit_calc",
        ):
            self.assertIn(required, names)
        for prompt in (
            "Turn on the desk light",
            "Save my trading strategy for BTC",
            "What's my ecommerce profit margin?",
            "Open VS Code on my laptop",
        ):
            self.assertTrue(needs_tool_support(prompt), prompt)

    def test_brain2_commands_and_chat_cross_link(self):
        added = self.brain.handle(
            "brain2 add trading | strategy | EMA Pullback | Buy 20 EMA pullback in uptrend with 1% risk."
        )
        self.assertIn("Saved to Second Brain", added)
        found = self.brain.handle("brain2 search EMA Pullback")
        self.assertIn("EMA Pullback", found)
        with mock.patch("zeno.brain.call_brain", return_value={"content": "Use 1% risk [S1]."}) as cb:
            self.brain.chat("What is my trading EMA Pullback strategy?")
        prompt_sent = cb.call_args.args[0]
        self.assertIn("second-brain:trading", prompt_sent)
        self.assertIn("EMA Pullback", prompt_sent)

    def test_tool_execution_for_second_brain_profit_and_approvals(self):
        out_save = execute_tool_call(
            self.brain,
            "brain2_save",
            {"domain": "ecommerce", "kind": "playbook", "title": "Bundle Rule", "content": "Offer 2-pack upsell at checkout."},
        )
        self.assertIn("Saved to Second Brain", out_save)
        out_recall = execute_tool_call(self.brain, "brain2_recall", {"query": "Bundle Rule", "domain": "ecommerce"})
        self.assertIn("Bundle Rule", out_recall)
        out_profit = execute_tool_call(
            self.brain, "profit_calc", {"cost": 10, "price": 30, "fees": 2, "shipping": 5}
        )
        self.assertIn("Margin: 13.0", out_profit)
        out_home = execute_tool_call(
            self.brain, "home_control", {"target": "light.desk", "action": "on", "provider": "home"}
        )
        self.assertIn("Approval", out_home)
        out_desk = execute_tool_call(
            self.brain, "desktop_control", {"do": "click", "x": 100, "y": 200}
        )
        self.assertIn("Approval", out_desk)

    def test_voice_mode_allows_tool_calling_and_speaks_final_answer(self):
        class FakeSpeech:
            def __init__(self):
                self.chunks = []

            def feed(self, text):
                self.chunks.append(text)

        speech = FakeSpeech()
        token = current_speech.set(speech)
        try:
            with mock.patch("zeno.workstation.open_app", return_value={"ok": True, "detail": "launched calc"}), \
                 mock.patch("zeno.brain.call_brain", side_effect=[
                     {"content": "", "tool_calls": [{"name": "open_app", "arguments": {"name": "calc"}}]},
                     {"content": "Calculator is open."},
                 ]) as cb:
                reply = self.brain.chat("open calculator")
        finally:
            current_speech.reset(token)
        self.assertIn("Calculator is open.", reply)
        self.assertTrue(cb.call_args_list[0].kwargs.get("tools"))
        self.assertEqual(len(cb.call_args_list), 2)


if __name__ == "__main__":
    unittest.main()
