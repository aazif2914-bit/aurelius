#!/usr/bin/env python3
"""AURELIUS entry point: interactive chat, one-shot commands, dashboard, scheduler."""
from __future__ import annotations

import sys

from aurelius import __version__
from aurelius.brain import HELP, Brain
from aurelius.memory import Memory


def repl(brain: Brain) -> int:
    print(f"AURELIUS v{__version__} — personal agent online. Type `help`.")
    while True:
        try:
            line = input("\nBoss › ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nStanding by, Boss.")
            return 0
        if line.lower() in ("exit", "quit"):
            print("Standing by, Boss.")
            return 0
        try:
            reply = brain.handle(line)
            print(reply)
            # Spoken replies (free TTS + warp) when voice is on; never for voice commands themselves.
            if brain.voice_on and not line.lower().startswith("voice"):
                from aurelius.voice import speak as voice_speak

                short = " ".join(reply.split())
                voice_speak(short, brain.voice_profile)
        except Exception as e:  # noqa: BLE001 - keep the agent alive
            print(f"Boss, that hit a snag: {e}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    brain = Brain(Memory())
    if "--voice" in argv:
        brain.voice_on = True
        argv = [a for a in argv if a != "--voice"]
    if argv and argv[0] == "dashboard":
        from aurelius.dashboard import serve

        port = int(argv[1]) if len(argv) > 1 and argv[1].isdigit() else 8765
        serve(brain, port=port)
        return 0
    if argv and argv[0] == "daemon":
        from aurelius.scheduler import daemon

        daemon(brain.memory, interval_s=60)
        return 0
    if argv and argv[0] == "service":
        # Autostart target: dashboard (background thread) + scheduler loop.
        from aurelius.dashboard import serve_async
        from aurelius.scheduler import daemon

        server = serve_async(brain, port=8765)
        print("AURELIUS service online: dashboard http://127.0.0.1:8765 + scheduler.")
        try:
            daemon(brain.memory, interval_s=60)
        except KeyboardInterrupt:
            server.shutdown()
        return 0
    if argv and argv[0] == "chat":
        return repl(brain)
    if argv:
        print(brain.handle(" ".join(argv)))
        return 0
    return repl(brain)


if __name__ == "__main__":
    raise SystemExit(main())
