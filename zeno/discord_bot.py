"""Discord bot (optional): answers messages through the Brain.

Needs the optional `discord.py` package and a bot token (DISCORD_BOT_TOKEN
env or `discord.token` in config.json). Without either, status() reports
honestly and nothing runs.
"""
from __future__ import annotations

import importlib.util
import os
import threading

from .config import load_settings


def _token() -> str:
    cfg = load_settings().get("discord") or {}
    return cfg.get("token") or os.environ.get("DISCORD_BOT_TOKEN") or ""


def discord_status() -> dict:
    return {"installed": importlib.util.find_spec("discord") is not None,
            "configured": bool(_token()),
            "detail": ("ready" if _token() else
                       "no bot token — set DISCORD_BOT_TOKEN or discord.token in config/config.json")}


def start_bot(brain) -> dict:
    """Start the bot on a daemon thread. Returns honest status immediately."""
    if importlib.util.find_spec("discord") is None:
        return {"ok": False, "detail": "discord.py not installed — pip install discord.py"}
    token = _token()
    if not token:
        return {"ok": False, "detail": discord_status()["detail"]}

    def _run():
        import discord

        intents = discord.Intents.default()
        intents.message_content = True
        client = discord.Client(intents=intents)

        @client.event
        async def on_message(message):
            if message.author == client.user:
                return
            try:
                reply = brain.handle(message.content or "")
            except Exception as e:  # noqa: BLE001
                reply = f"Boss, that hit a snag: {e}"
            await message.channel.send(reply[:1900])

        client.run(token)

    threading.Thread(target=_run, daemon=True, name="zeno-discord").start()
    return {"ok": True, "detail": "Discord bot starting in the background"}
