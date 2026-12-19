import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zeno.brain import Brain
from zeno.memory import Memory
from zeno.conversation import run_turn
from zeno.initiative import welcome


class PersistentProfile(unittest.TestCase):
    def test_profile_and_greeting_survive_close_and_reopen(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "memory.db"
            with patch("zeno.providers.router.call_brain", side_effect=AssertionError("Cloud request")):
                memory = Memory(db)
                brain = Brain(memory)
                for text in [
                    "My name is Mira", "My current project is Atlas",
                    "My goal is finish Atlas", "My favorite color is blue",
                    "My favorite food is pasta", "My hobby is cycling",
                    "My occupation is designer", "My birthday is June 2",
                ]:
                    run_turn(brain, text, "text")
                memory.remember("I enjoy cycling by the sea", source="chat #0", topic="user-profile")
                memory.close()
                memory = Memory(db)
                brain = Brain(memory)
                self.assertIn("Mira", welcome(memory)["title"])
                self.assertIn("Atlas", welcome(memory)["detail"])
                self.assertIn("blue", run_turn(brain, "What is my favorite color?", "text")["reply"])
                self.assertIn("cycling by the sea", run_turn(brain, "What do you know about me?", "text")["reply"])
                memory.close()
