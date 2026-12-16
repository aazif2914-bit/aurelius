"""Speak a complete first sentence while a text-capable route is still replying."""
from __future__ import annotations

import re
import threading
from contextvars import ContextVar
from queue import SimpleQueue

from .persona import delivery_for, is_persona_leak
from .private_text import mask_secrets

current_speech = ContextVar("current_early_speech", default=None)
_END = re.compile(r'(?<=[.!?])(?:["”’])?\s+')
_SPOKEN = re.compile(r"^[^\d<>\[\]{}@#*`]{8,210}$")
_ABBREVIATIONS = ("mr.", "ms.", "mrs.", "dr.", "vs.", "e.g.", "i.e.", "etc.")


class EarlySpeech:
    def __init__(self, brain, request: str):
        from .voice import playback_epoch
        self.epoch = playback_epoch()
        self.brain = brain
        self.delivery = delivery_for(request)
        self.buffer = ""
        self.first = ""
        self.thread = None
        self.queue = SimpleQueue()

    def feed(self, chunk: str) -> None:
        if self.first or len(self.buffer) > 240:
            return
        self.buffer += chunk
        boundary = _END.search(self.buffer)
        if not boundary:
            return
        line = self.buffer[:boundary.end()].strip()
        if (not _SPOKEN.fullmatch(line) or line.lower().endswith(_ABBREVIATIONS)
                or is_persona_leak(line) or mask_secrets(line) != line
                or any(word in line.lower() for word in ("http", "transcript", "password", "api key"))):
            return
        self.first = line
        self.queue.put(line)
        self.thread = threading.Thread(target=self._play, name="zeno-early-reply", daemon=True)
        self.thread.start()

    def _play(self) -> None:
        from .ears import _speak_reply
        from .voice import playback_epoch

        while True:
            text = self.queue.get()
            if text is None or self.epoch != playback_epoch():
                return
            _speak_reply(self.brain, text, self.delivery)

    def finish(self, reply: str | None, wait: bool = False) -> bool:
        if self.thread is None:
            return False
        if reply is not None:
            tail = reply.removeprefix(self.first).strip()
            if tail and tail != reply.strip():
                self.queue.put(mask_secrets(tail))
            elif tail and reply.strip() != self.first:
                # The final grounding pass changed the answer; say the corrected version.
                self.queue.put(mask_secrets(reply.strip()))
        self.queue.put(None)
        if wait:
            self.thread.join()
        self.thread = None
        return True
