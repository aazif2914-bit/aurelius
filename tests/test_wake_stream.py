"""Streaming wake-word: fake sounddevice drives the real VAD callback."""
import json
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import urlopen

from zeno import ears
from zeno.dashboard import serve_async
from zeno.memory import Memory


class _FakeStream:
    instances = []

    def __init__(self, **kwargs):
        self.callback = kwargs.get("callback")
        _FakeStream.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class StreamingWakeTests(unittest.TestCase):
    def setUp(self):
        _FakeStream.instances = []
        self.fake_sd = types.ModuleType("sounddevice")
        self.fake_sd.InputStream = _FakeStream
        self.brain = Mock()
        self.brain.handle.return_value = "done"
        self.brain._speaking = False

    def tearDown(self):
        ears.stop_wake_service()

    @unittest.skipUnless(__import__("importlib.util", fromlist=["find_spec"]).find_spec("numpy"),
                         "numpy not installed (optional streaming dependency)")
    def test_streaming_vad_segment_reaches_brain_on_wake_word(self):
        import numpy as np
        with patch.dict(sys.modules, {"sounddevice": self.fake_sd}), \
             patch.object(ears, "_streaming_available", return_value=True), \
             patch.object(ears, "transcribe_file",
                          return_value={"ok": True, "text": "hey zeno briefing"}) as transcribe:
            r = ears.start_wake_service(self.brain)
            self.assertTrue(r["ok"])
            self.assertIn("streaming", r["detail"])
            for _ in range(50):
                if _FakeStream.instances:
                    break
                time.sleep(0.05)
            self.assertTrue(_FakeStream.instances)
            cb = _FakeStream.instances[0].callback
            self.assertIsNotNone(cb)
            speech = np.full((ears._STREAM_BLOCK, 1), 8000, dtype=np.int16)
            silence = np.zeros((ears._STREAM_BLOCK, 1), dtype=np.int16)
            for _ in range(20):
                cb(speech, ears._STREAM_BLOCK, None, None)
            for _ in range(15):
                cb(silence, ears._STREAM_BLOCK, None, None)
            for _ in range(60):
                if ears.streaming_status()["heard"] >= 1:
                    break
                time.sleep(0.05)
        transcribe.assert_called()
        self.brain.handle.assert_called_once_with("briefing")
        status = ears.streaming_status()
        self.assertEqual(status["heard"], 1)
        self.assertGreaterEqual(status["segments"], 1)
        self.assertEqual(status["last_command"], "briefing")
        self.assertTrue(status["awake"])

    def test_wake_word_handles_whisper_mishears(self):
        for heard in ("Hey Zeno, open the stats", "hey zano briefing",
                      "hi zino, system status", "Okay Zenoh briefing"):
            woke, directive = ears.split_wake_word(heard)
            self.assertTrue(woke, heard)
            self.assertTrue(directive, heard)
        woke, directive = ears.split_wake_word("the system is fast")
        self.assertFalse(woke)
        self.assertEqual(directive, "the system is fast")
        woke, directive = ears.split_wake_word("hey zeno")
        self.assertTrue(woke)
        self.assertEqual(directive, "")

    def test_companion_followup_speaks_the_reply(self):
        import zeno.config as cfg

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td, \
             patch.object(cfg, "CONFIG_DIR", Path(td)), \
             patch("zeno.voice.speak", return_value={"ok": True}) as speak:
            brain = Mock()
            brain.handle.return_value = "Done, Boss."
            brain.voice_on = True
            brain._speaking = False
            ears._stream_state.update({"awake_until": time.time() + 10, "heard": 0,
                                       "last_reply": "", "mode": "companion"})
            ears._handle_utterance(brain, "system status")
        brain.handle.assert_called_once_with("system status")
        speak.assert_called_once()
        self.assertEqual(ears._stream_state["last_reply"], "Done, Boss.")

    def test_streaming_status_and_level_endpoints(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            memory = Memory(Path(td) / "wake.db")
            brain = Mock(memory=memory)
            server = serve_async(brain, port=0)
            try:
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/wake/status", timeout=5) as resp:
                    wake = json.loads(resp.read())
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/mic/level", timeout=5) as resp:
                    level = json.loads(resp.read())
            finally:
                server.shutdown()
                server.server_close()
                memory.close()
        self.assertIn("streaming", wake)
        self.assertIn("level", level)
        self.assertIn("available", level)


if __name__ == "__main__":
    unittest.main()
