import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from zeno.brain import Brain
from zeno.conversation import run_turn
from zeno.memory import Memory, _workspace_database
from zeno.persona import delivery_for
from zeno import memory


class CompanionContinuityTests(unittest.TestCase):
    def test_welcome_reads_saved_profile_after_restart(self):
        from zeno.initiative import welcome

        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "memory.db"
            first = Memory(db)
            try:
                brain = Brain(first)
                run_turn(brain, "Remember that my name is Mira.", "text")
                run_turn(brain, "My current project is Lantern.", "voice")
            finally:
                first.close()
            reopened = Memory(db)
            try:
                message = welcome(reopened)
                self.assertTrue(message["title"].endswith(", Mira."))
                self.assertIn("Lantern", message["detail"])
                fact = next(row for row in reopened.companion_details() if row["topic"] == "name")
                reopened.change_fact(fact["id"], None)
                self.assertNotIn("Mira", welcome(reopened)["title"])
            finally:
                reopened.close()

    def test_voice_and_named_conversation_continue_after_reopen(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            db = Path(folder) / "memory.db"
            first = Memory(db)
            thread = first.create_thread()["id"]
            first.set_active_conversation(thread)
            first.save_turn("My prototype is called Lantern.", "I have the name.", "text", thread_id=thread)
            first.close()

            second = Memory(db)
            self.addCleanup(second.close)
            self.assertEqual(second.active_conversation(), thread)
            brain = Brain(second)
            with patch("zeno.brain.call_brain", return_value={"content": "Lantern."}) as model:
                turn = run_turn(brain, "What was the prototype called?", "voice")
            self.assertIn("My prototype is called Lantern.", model.call_args.args[0])
            self.assertEqual(turn["thread_id"], thread)
            self.assertTrue(second.delete_thread(thread))
            self.assertEqual(second.active_conversation(), 0)

    def test_preferences_update_and_are_shared_without_mixing_threads(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            store = Memory(Path(folder) / "memory.db")
            self.addCleanup(store.close)
            brain = Brain(store)
            old_thread = store.create_thread()["id"]
            new_thread = store.create_thread()["id"]
            run_turn(brain, "My name is Mira.", "text", thread_id=old_thread)
            run_turn(brain, "I prefer detailed answers.", "voice", thread_id=old_thread)
            run_turn(brain, "I prefer concise answers.", "voice", thread_id=new_thread)
            store.save_turn("private project code is maple", "Recorded.", "text", thread_id=old_thread)
            with patch("zeno.brain.call_brain", return_value={"content": "Here’s the short version."}) as model:
                run_turn(brain, "What causes rain?", "text", thread_id=new_thread)
            prompt = model.call_args.args[0]
            self.assertIn("Mira", prompt)
            self.assertIn("concise", prompt)
            self.assertNotIn("maple", prompt)
            self.assertNotIn("detailed", prompt)

    def test_project_package_and_source_resolve_the_same_database(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            root = Path(folder)
            (root / "main.py").touch()
            (root / "zeno").mkdir()
            (root / "zeno" / "memory.py").touch()
            exe_root = root / "dist" / "new-build" / "Zeno"
            with patch.object(memory, "ROOT", exe_root), patch("sys.frozen", True, create=True):
                self.assertEqual(_workspace_database(), root / "data" / "zeno.db")

    def test_delivery_uses_clear_cues(self):
        self.assertEqual(delivery_for("I got the job!"), "bright")
        self.assertEqual(delivery_for("I'm overwhelmed."), "gentle")
        self.assertEqual(delivery_for("Can you check something?"), "natural")


class RestartRecovery(unittest.TestCase):
    def test_edit_forget_and_interrupted_workflow_survive_reopen(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        from zeno.memory import Memory

        with TemporaryDirectory() as directory:
            path = Path(directory) / "restart.db"
            memory = Memory(path)
            fact = memory.remember("Project Kite uses red", "boss")
            memory.remember("Kite is due in March", "background")
            self.assertTrue(memory.change_fact(fact, "Project Kite uses blue"))
            objective = memory.create_objective("review project")
            memory.update_objective(objective, "running")
            first = memory.create_objective_task(objective, "researcher", "Read files")
            second = memory.create_objective_task(objective, "scribe", "Write report")
            memory.update_objective_task(first, "done", "Read three files.")
            memory.update_objective_task(second, "running")
            memory.close()

            recovered = Memory(path)
            self.addCleanup(recovered.close)
            with patch("zeno.memory._process_alive", return_value=False):
                recovered.recover_workflows()
            self.assertEqual(recovered.recall("Kite?")[0]["text"], "Project Kite uses blue")
            run = recovered.get_objective(objective)
            self.assertEqual(run["status"], "interrupted")
            self.assertEqual([task["status"] for task in run["tasks"]], ["done","interrupted"])
            self.assertTrue(recovered.change_fact(fact, None))
            recovered.close()
            self._cleanups.pop()
            final = Memory(path)
            try:
                self.assertEqual(len(final.recall("Kite")), 1)
            finally:
                final.close()
