"""Structured tool definitions and dispatcher for Brain.chat()."""
from __future__ import annotations

import json
import re

CHAT_TOOLS: list[dict] = [
    {
        "name": "recall_memory",
        "description": "Search Zeno's local SQLite memory for personal facts, notes, or ingested documents.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Topic or keywords to look up in memory."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "save_memory",
        "description": "Save a durable fact or preference to Zeno's local memory.",
        "parameters": {
            "type": "object",
            "properties": {
                "fact": {"type": "string", "description": "Concise factual statement to remember."},
                "topic": {"type": "string", "description": "Short topic label."},
            },
            "required": ["fact"],
        },
    },
    {
        "name": "search_web",
        "description": "Search the live internet for up-to-date facts, news, or documentation.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Web search query."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "open_app",
        "description": "Launch a desktop application or Chrome profile on the user's computer.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "App name (e.g. chrome, calculator, vscode) or 'chrome <profile>'."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "add_reminder",
        "description": "Create a local reminder after a given delay in minutes.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "What to remind the user about."},
                "minutes": {"type": "integer", "description": "Delay in minutes (default 10)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "read_document",
        "description": "Read and index a local PDF, DOCX, or text file into Zeno's memory.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Local file path."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "start_workflow",
        "description": "Queue a multi-agent workflow objective in Zeno's orchestrator.",
        "parameters": {
            "type": "object",
            "properties": {
                "goal": {"type": "string", "description": "Objective or workflow goal to run."},
            },
            "required": ["goal"],
        },
    },
]

_TOOL_INTENT_RE = re.compile(
    r"\b(?:open|launch|start|remind|reminder|schedule|remember|recall|memory|workflow|"
    r"automate|search|look up|google|pdf|docx|document|file|chrome|profile)\b",
    re.I,
)


def needs_tool_support(text: str) -> bool:
    return bool(_TOOL_INTENT_RE.search(text or ""))


def _parse_args(raw_args) -> dict:
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str) and raw_args.strip():
        try:
            parsed = json.loads(raw_args)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def execute_tool_call(brain, name: str, raw_args) -> str:
    args = _parse_args(raw_args)
    mem = brain.memory
    if name == "recall_memory":
        q = str(args.get("query") or "").strip()
        hits = mem.recall(q, limit=6) if q else []
        if not hits:
            return f"No saved memory matching {q!r}."
        return "\n".join(f"- {h['text']} (source: {h['source']})" for h in hits)
    if name == "save_memory":
        fact = str(args.get("fact") or "").strip()
        topic = str(args.get("topic") or "chat").strip()
        if not fact:
            return "No fact provided."
        mem.remember(fact, source="chat-tool", topic=topic)
        return f"Saved to memory: {fact}"
    if name == "search_web":
        from .ecommerce import scout

        q = str(args.get("query") or "").strip()
        rows = scout(q, limit=4) if q else []
        if not rows:
            return f"No web results found for {q!r}."
        return "\n".join(
            f"- {r.get('title', '')}: {r.get('snippet', '')} ({r.get('url', '')})"
            for r in rows[:4]
        )
    if name == "open_app":
        from .workstation import open_app, open_chrome_profile

        target = str(args.get("name") or "").strip()
        if target.lower().startswith("chrome "):
            res = open_chrome_profile(target[7:].strip())
        else:
            res = open_app(mem.resolve_app_alias(target))
        return res.get("detail") or ("Opened." if res.get("ok") else "Could not open app.")
    if name == "add_reminder":
        from .workstation import add_reminder

        what = str(args.get("text") or "").strip()
        mins = max(1, int(args.get("minutes") or 10))
        if not what:
            return "No reminder text provided."
        item = add_reminder(what, minutes=mins)
        return f"Reminder #{item['id']} set for {mins} minute(s): {item['text']}"
    if name == "read_document":
        from .office import ingest_document

        res = ingest_document(mem, str(args.get("path") or ""))
        if not res.get("ok"):
            return res.get("detail") or "Could not read document."
        return f"{res['detail']}\nPreview: {res.get('preview', '')}"
    if name == "start_workflow":
        from .orchestrator import start_objective

        goal = str(args.get("goal") or "").strip()
        if not goal:
            return "No workflow goal provided."
        oid = start_objective(brain, goal)
        return f"Workflow #{oid} queued for: {goal}"
    return f"Unknown tool: {name}"
