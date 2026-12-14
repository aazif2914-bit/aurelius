import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from zeno.brain import Brain
from zeno.conversation import run_turn
from zeno.memory import Memory
from zeno.providers import opencode_service
from zeno.providers.base import ProviderError


class ConversationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "conversation.db"
        self.memory = Memory(self.path)
        self.addCleanup(self.memory.close)
        self.brain = Brain(self.memory)

    def test_voice_memory_survives_a_reopen_and_explicit_recall_works_offline(self):
        with patch("zeno.brain.call_brain", return_value={"content": "I'll keep that in mind."}):
            run_turn(self.brain, "My Atlas prototype is mint green.", "voice")
        reopened = Memory(self.path)
        self.addCleanup(reopened.close)
        with patch("zeno.brain.call_brain") as model:
            reply = run_turn(Brain(reopened), "What did I say about Atlas?", "text")["reply"]
        self.assertIn("mint green", reply)
        model.assert_not_called()

    def test_recent_exchange_is_sent_to_the_model_on_followup(self):
        with patch("zeno.brain.call_brain", return_value={"content": "We could try cyan."}) as model:
            run_turn(self.brain, "Pick a color for my Atlas prototype.", "text")
            run_turn(self.brain, "What would you pair it with?", "text")
        prompt = model.call_args.args[0]
        self.assertIn("We could try cyan.", prompt)
        self.assertIn("CURRENT REQUEST", prompt)

    def test_credentials_are_excluded_from_conversation(self):
        with patch("zeno.config.set_key"):
            result = run_turn(self.brain, "Hey Zeno, keys set openai test-secret", "text")
        self.assertEqual(result["text"], "")
        self.assertEqual(self.memory.recent_turns(), [])
        self.assertNotIn("test-secret", str(self.memory.recent_audit()))

    def test_thread_followup_uses_open_conversation_and_file_text(self):
        first = self.memory.create_thread()["id"]
        second = self.memory.create_thread()["id"]
        self.memory.save_turn("Other project", "Other project reply", "text", thread_id=first)
        self.memory.save_turn("Jupiter project", "Jupiter project reply", "voice", thread_id=second)
        attachment = {"name": "plan.txt", "text": "Launch checklist includes a violet cable."}
        with patch("zeno.brain.call_brain", return_value={"content": "Check the cable [S1]."}) as model:
            turn = run_turn(self.brain, "Review the plan", "text", thread_id=second, attachments=[attachment])
        prompt = model.call_args.args[0]
        self.assertIn(attachment["text"], prompt)
        self.assertIn("Jupiter project reply", prompt)
        self.assertNotIn("Other project reply", prompt)
        self.assertEqual(turn["attachment_names"], ["plan.txt"])
        saved = self.memory.thread_turns(second)[-1]
        self.assertEqual(saved["id"], turn["id"])
        self.assertEqual(saved["attachment_names"], ["plan.txt"])
        self.assertNotIn(attachment["text"], str(saved))

    def test_web_lookup_can_return_sources_without_a_model(self):
        with patch("zeno.brain.scout", return_value=[
            {"title": "SQLite", "url": "https://example.test/sqlite", "snippet": "An embedded database."}
        ]), patch("zeno.brain.call_brain", side_effect=ProviderError("unavailable", "test")):
            reply = self.brain.handle("look up SQLite")
        self.assertIn("An embedded database.", reply)
        self.assertIn("https://example.test/sqlite", reply)

    def test_open_code_text_uses_the_selected_model_in_the_generation_request(self):
        with patch.object(opencode_service, "discover_service_url", return_value="http://localhost"), \
             patch.object(opencode_service, "service_auth", return_value=None), \
             patch.object(opencode_service, "_session_call") as session, \
             patch.object(opencode_service.requests, "post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"text": "Standing by."}
            result = opencode_service.call_service("A test", None, "example/chat-model")
        self.assertEqual(post.call_args.kwargs["json"]["model"],
                         {"providerID": "example", "id": "chat-model"})
        self.assertEqual(result["model"], "example/chat-model")
        session.assert_not_called()
