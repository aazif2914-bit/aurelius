import threading
import queue
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from zeno import speaker, ears, config

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipUnless(np is not None, "optional companion audio dependencies")
class LocalAudio(unittest.TestCase):
    def test_echo_and_double_talk(self):
        rng = np.random.default_rng(31)
        echo = speaker.Echo.__new__(speaker.Echo)
        echo.samples = rng.normal(0, 2100, 8000).astype(np.float32)
        echo.start = 0
        x = echo.samples[4200:5224] * .54
        other = rng.normal(0, 1800, len(x))
        with patch("zeno.speaker.time.monotonic", return_value=.4):
            self.assertEqual(echo.clean(x.astype("<i2").tobytes()), bytes(2048))
            mixed = (x+other).astype("<i2").tobytes()
            clean = np.frombuffer(echo.clean(mixed), "<i2")
            self.assertLess(np.std(clean-other), np.std(x)*.2)

    def test_profile_and_forget(self):
        with tempfile.TemporaryDirectory() as root, patch.object(config, "DATA_DIR", Path(root)):
            np.save(speaker.profile(), np.array([0., 1.]))
            with patch.object(speaker, "embedding", return_value=np.array([1., 0.])):
                self.assertFalse(speaker.matches(b"sample"))
            speaker.manage("forget")
            self.assertFalse(speaker.profile().exists())

    def test_interrupt_filters_echo_and_respects_mute(self):
        work = queue.Queue()
        with patch.dict(ears._wake_service, queue=work), patch.object(config, "interaction_settings", return_value={"interruptions": True}), \
                patch.object(speaker, "matches", return_value=True), patch.object(ears, "capture_is_current", return_value=True) as current, \
                patch("zeno.voice.stop_playback") as stop, patch("zeno.voice.playback_epoch", return_value=2), \
                patch.object(ears, "_faster_whisper_transcribe", return_value={"text":"Hey Zeno, hello"}):
            def run(spoken):
                self.assertTrue(ears._interrupt_busy.acquire(False))
                ears._interrupt(bytes(32000), 1, threading.Event(), spoken, 2)
            run("Hey Zeno, hello.")
            stop.assert_not_called()
            run("A different answer")
            stop.assert_called_once()
            self.assertEqual(work.get_nowait()[3], "Hey Zeno, hello")
            current.return_value = False
            run("Another reply")
            self.assertTrue(work.empty())
            stop.assert_called_once()
