"""Minimal MCP client over stdio (line-delimited JSON-RPC 2.0).

Servers are configured in config.json:
  "mcp_servers": [{"name": "fs", "command": "python", "args": ["server.py"]}]
Commands: `mcp servers`, `mcp tools <server>`, `mcp call <server> <tool> | <json args>`.
Reads run on a daemon thread so a silent server times out instead of hanging.
"""
from __future__ import annotations

import json
import queue
import subprocess
import threading

from .config import hidden_subprocess_kwargs, load_settings


def configured_servers() -> list[dict]:
    servers = load_settings().get("mcp_servers") or []
    out = []
    for s in servers:
        if isinstance(s, dict) and s.get("name") and s.get("command"):
            out.append({"name": str(s["name"]), "command": str(s["command"]),
                        "args": [str(a) for a in s.get("args") or []]})
    return out


class StdioMCP:
    def __init__(self, name: str, command: str, args: list[str]):
        self.name = name
        self.proc = subprocess.Popen([command, *args], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, encoding="utf-8", errors="replace",
                                     **hidden_subprocess_kwargs())
        self._next_id = 0
        self._lines: queue.Queue = queue.Queue()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self):
        try:
            for line in self.proc.stdout:  # type: ignore[union-attr]
                self._lines.put(line)
        except Exception:
            pass

    def request(self, method: str, params: dict | None = None, timeout: float = 30) -> dict:
        self._next_id += 1
        rid = self._next_id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}
        self.proc.stdin.write(json.dumps(msg) + "\n")  # type: ignore[union-attr]
        self.proc.stdin.flush()  # type: ignore[union-attr]
        while True:
            line = self._lines.get(timeout=timeout)
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if data.get("id") == rid:
                if "error" in data:
                    raise RuntimeError(str(data["error"])[:300])
                return data.get("result") or {}

    def notify(self, method: str, params: dict | None = None) -> None:
        msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        self.proc.stdin.write(json.dumps(msg) + "\n")  # type: ignore[union-attr]
        self.proc.stdin.flush()  # type: ignore[union-attr]

    def initialize(self) -> dict:
        result = self.request("initialize", {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "zeno", "version": "1"}})
        self.notify("notifications/initialized")
        return result

    def list_tools(self) -> list[dict]:
        return (self.request("tools/list") or {}).get("tools") or []

    def call_tool(self, tool: str, arguments: dict | None = None) -> dict:
        return self.request("tools/call", {"name": tool, "arguments": arguments or {}})

    def close(self) -> None:
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass


def with_server(name: str, fn):
    server = next((s for s in configured_servers() if s["name"] == name), None)
    if server is None:
        return {"ok": False, "detail": f"no MCP server named {name} in config (mcp_servers)"}
    client = None
    try:
        client = StdioMCP(server["name"], server["command"], server["args"])
        client.initialize()
        return {"ok": True, "result": fn(client)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:300]}
    finally:
        if client is not None:
            client.close()
