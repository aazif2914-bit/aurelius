"""Manual talk must respect mute while playback is winding down."""
import unittest
from unittest.mock import patch
from zeno import ears


class TalkInterruption(unittest.TestCase):
    def test_playback_releases_before_capture(self):
        with patch.dict(ears._speech_state, phase="speaking"), \
                patch.object(ears, "mic_enabled", return_value=True), \
                patch("zeno.voice.stop_playback", side_effect=lambda: ears._speech_state.update(phase="idle")) as stop, \
                patch.object(ears, "listen_once", return_value={"ok": True}) as listen:
            self.assertTrue(ears.listen_for_turn(5)["ok"])
            stop.assert_called_once()
            listen.assert_called_once_with(timeout_s=5)

    def test_mute_during_stop_invalidates_request(self):
        with patch.dict(ears._speech_state, phase="speaking"), \
                patch.object(ears, "mic_enabled", side_effect=[True, False]), \
                patch("zeno.voice.stop_playback", side_effect=lambda: ears._speech_state.update(phase="idle")), \
                patch.object(ears, "listen_once") as listen:
            self.assertFalse(ears.listen_for_turn()["ok"])
            listen.assert_not_called()
