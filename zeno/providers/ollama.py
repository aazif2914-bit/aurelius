"""Generate short text on the laptop's fixed Ollama loopback endpoint."""
from __future__ import annotations

import json
import requests

from .base import ProviderError, collect_reply, finish, request_timeout

MODEL = "qwen3.5:0.8b"
URL = "http://127.0.0.1:11434"


def status() -> dict:
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.get(URL + "/api/tags", timeout=1.5)
            response.raise_for_status()
            models = [item.get("name") for item in response.json().get("models", [])]
        return {"running": True, "installed": MODEL in models, "model": MODEL}
    except (requests.RequestException, ValueError):
        return {"running": False, "installed": False, "model": MODEL}


def call_ollama(prompt: str, system: str) -> dict:
    messages = [
        {"role": "system", "content": system[:2400]},
        {"role": "user", "content": prompt[-4600:]},
    ]
    payload = {"model": MODEL, "messages": messages, "stream": True, "think": False,
               "keep_alive": 0, "options": {"num_ctx": 2048, "num_predict": 160}}

    def generate():
        with requests.Session() as session:
            session.trust_env = False
            with session.post(URL + "/api/chat", json=payload,
                              stream=True, timeout=(1.5, request_timeout(35))) as response:
                if response.status_code == 404:
                    raise ProviderError("needs_model", "Install the Ollama model with ollama pull " + MODEL)
                response.raise_for_status()
                for line in response.iter_lines(chunk_size=96):
                    request_timeout(35)
                    if not line:
                        continue
                    event = json.loads(line)
                    if event.get("error"):
                        raise ProviderError("unavailable", "Ollama could not run this model.")
                    yield (event.get("message") or {}).get("content", "")

    return collect_reply(generate(), MODEL, "ollama-local")
