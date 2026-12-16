from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zeno import config, workstation
from zeno.brain import Brain
from zeno.conversation import run_turn
from zeno.memory import Memory
from zeno.providers import router


class CompanionTests(TestCase):
    def test_local_turns_across_restart(self):
        with TemporaryDirectory() as tmp, patch.object(workstation, "REMINDERS_FILE", Path(tmp)/"reminders.json"), patch("zeno.brain.call_brain", side_effect=AssertionError):
            path = Path(tmp)/"test.db"
            b = Brain(Memory(path))
            try:
                run_turn(b, "My current project is Atlas", "voice")
                run_turn(b, "My goal is to ship Atlas", "text")
                run_turn(b, "Remind me in ten minutes to stretch", "voice")
            finally:
                b.memory.close()
            b = Brain(Memory(path))
            try:
                self.assertIn("Atlas", b.handle("What am I working on?"))
                self.assertIn("ship Atlas", b.handle("What is my goal?"))
                self.assertIn("stretch", b.handle("What needs my attention?"))
                self.assertIn("stretch", b.handle("Where did we leave off?"))
                self.assertEqual(b.handle("calculate 18 times 3"), "54")
            finally:
                b.memory.close()

    def test_fail_closed_chat(self):
        with TemporaryDirectory() as tmp, patch.object(config, "CONFIG_DIR", Path(tmp)), patch.object(router, "call_ollama", side_effect=OSError), patch.object(router, "call_service") as service, patch.object(router, "call_direct") as direct:
            config.set_interaction({"local_only": True})
            with self.assertRaises(router.ProviderError):
                router.call_brain("hello", provider="openai")
            service.assert_not_called()
            direct.assert_not_called()
