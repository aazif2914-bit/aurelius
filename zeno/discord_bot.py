"""Discord bot (optional): answers messages through the Brain.

Needs the optional `discord.py` package and a bot token (DISCORD_BOT_TOKEN
env or `discord.token` in config.json). Without either, status() reports
honestly and nothing runs.
"""
from __future__ import annotations

import importlib.util
import os
import threading

_bot_lock = threading.Lock()
_bot_state = "Stopped"

from .config import load_settings


def _token() -> str:
    cfg = load_settings().get("discord") or {}
    return cfg.get("token") or os.environ.get("DISCORD_BOT_TOKEN") or ""


def discord_status() -> dict:
    return {"installed": importlib.util.find_spec("discord") is not None,
            "configured": bool(_token()), "runtime": _bot_state,
            "detail": ("Unverified · bot token saved." if _token() else
                       "no bot token — set DISCORD_BOT_TOKEN or discord.token in config/config.json")}


def test_discord_connection() -> dict:
    import requests

    token = _token()
    if not token:
        return {"ok": False, "detail": "Needs setup · add a Discord bot token."}
    try:
        response = requests.get("https://discord.com/api/v10/users/@me",
                                headers={"Authorization": f"Bot {token}"}, timeout=8,
                                allow_redirects=False)
        if response.status_code == 200 and response.json().get("bot") is True:
            return {"ok": True, "detail": "Discord accepted the bot token."}
        return {"ok": False, "detail": f"Unverified · Discord returned HTTP {response.status_code}."}
    except (requests.RequestException, AttributeError, ValueError):
        return {"ok": False, "detail": "Unverified · unable to contact Discord."}


def start_bot(brain) -> dict:
    """Start the bot on a daemon thread. Returns honest status immediately."""
    if importlib.util.find_spec("discord") is None:
        return {"ok": False, "detail": "discord.py not installed — pip install discord.py"}
    token = _token()
    if not token:
        return {"ok": False, "detail": discord_status()["detail"]}
    raw_ids = (load_settings().get("discord") or {}).get("owner_ids")
    allowed = {str(value) for value in raw_ids if str(value).isdigit()} if isinstance(raw_ids, list) else set()
    if not allowed:
        return {"ok": False, "detail": "Set discord.owner_ids before starting the bot."}

    global _bot_state
    with _bot_lock:
        if _bot_state in ("Starting", "Online"):
            return {"ok": True, "detail": f"Discord bot: {_bot_state.lower()}."}
        _bot_state = "Starting"

    import discord

    def _run():

        # Discord supplies the message body in DMs without privileged intents.
        intents = discord.Intents.none()
        intents.dm_messages = True
        client = discord.Client(intents=intents)

        @client.event
        async def on_ready():
            _bot_state_update("Online")

        @client.event
        async def on_message(message):
            from .conversation import private_input

            if (message.author == client.user or message.guild is not None
                    or str(message.author.id) not in allowed):
                return
            try:
                text = message.content or ""
                if private_input(text):
                    return
                reply = brain.chat(text)
            except Exception:
                reply = "The model could not respond."
            await message.channel.send(reply[:1900])

        try:
            client.run(token)
        except Exception:
            _bot_state_update("Couldn’t connect")
        else:
            _bot_state_update("Stopped")

    threading.Thread(target=_run, daemon=True, name="zeno-discord").start()
    return {"ok": True, "detail": "Starting the Discord bot. Wait for it to come online."}


def _bot_state_update(state: str) -> None:
    global _bot_state
    with _bot_lock:
        _bot_state = state
