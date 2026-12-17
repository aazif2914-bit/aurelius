"""Declarative command registry for Brain._handle_inner()."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class CommandSpec:
    name: str
    matcher: Callable[[str, str], object]
    handler: Callable[[object, str, str, object], str | None]
    agent: str = ""
    help_text: str = ""


class CommandRegistry:
    def __init__(self):
        self._commands: list[CommandSpec] = []

    def register(
        self,
        name: str,
        matcher: Callable[[str, str], object],
        *,
        agent: str = "",
        help_text: str = "",
    ):
        def decorator(fn: Callable[[object, str, str, object], str | None]):
            self._commands.append(
                CommandSpec(name=name, matcher=matcher, handler=fn, agent=agent, help_text=help_text)
            )
            return fn

        return decorator

    def dispatch(self, brain, text: str, low: str) -> str | None:
        for spec in self._commands:
            matched = spec.matcher(text, low)
            if matched:
                out = spec.handler(brain, text, low, matched)
                if out is not None:
                    return out
        return None

    def list_commands(self) -> list[dict]:
        return [{"name": c.name, "agent": c.agent, "help": c.help_text} for c in self._commands]


COMMAND_REGISTRY = CommandRegistry()


@COMMAND_REGISTRY.register(
    "workflow_natural_plan",
    lambda t, low: re.match(r"^(?:please\s+)?plan\s+(?:a\s+)?(?:business\s+)?workflow\s+(?:for|to)\s+(.+)$", t, re.I),
    agent="architect",
    help_text="plan a workflow for <goal>",
)
def _handle_workflow_plan(brain, text: str, low: str, match) -> str:
    from .orchestrator import run_objective

    return run_objective(brain, match.group(1).strip(" .!?"), execute=False)


@COMMAND_REGISTRY.register(
    "workflow_natural_run",
    lambda t, low: re.match(r"^(?:please\s+)?(?:run|start|create|build|automate)\s+(?:a\s+)?(?:business\s+)?workflow\s+(?:for|to)\s+(.+)$", t, re.I),
    agent="operator",
    help_text="run a workflow for <goal>",
)
def _handle_workflow_run(brain, text: str, low: str, match) -> str:
    from .orchestrator import start_objective

    oid = start_objective(brain, match.group(1).strip(" .!?"))
    return f"Workflow #{oid} is queued. Track it with `objective status {oid}` or in Workflows."


@COMMAND_REGISTRY.register(
    "document_ingest",
    lambda t, low: re.match(r"^(?:learn\s+file|read\s+pdf|ingest\s+(?:pdf|doc|file))\s+(.+)$", t, re.I),
    agent="memory",
    help_text="learn file <path> / read pdf <path>",
)
def _handle_document_ingest(brain, text: str, low: str, match) -> str:
    from .actions import ActionResult
    from .office import ingest_document

    res = ingest_document(brain.memory, match.group(1).strip())
    if not res.get("ok"):
        return ActionResult(f"Boss, {res.get('detail', 'could not read that file.')}", "failed")
    return ActionResult(f"{res['detail']}\nPreview: {res.get('preview', '')}", "done")


@COMMAND_REGISTRY.register(
    "youtube_explain",
    lambda t, low: (
        re.search(r"https?://[^\s'\"]+", t)
        if any(w in low for w in ("explain", "summarize", "summarise", "what is this", "what's this",
                                  "tell me about", "watch and explain", "breakdown", "break down"))
        and "watch and learn" not in low and "build" not in low and "website" not in low
        else None
    ),
    agent="researcher",
    help_text="explain <youtube-or-shorts-url>",
)
def _handle_youtube_explain(brain, text: str, low: str, match) -> str | None:
    from .learning import youtube_video_id
    from .video_build import explain_video

    url = match.group(0).strip(".,)")
    if not youtube_video_id(url):
        return None
    return explain_video(brain.memory, url, text)


@COMMAND_REGISTRY.register(
    "chrome_profile_open",
    lambda t, low: re.match(r"^(?:open|launch|start)\s+chrome(?:\s+(?:with\s+)?(.+))?$", t, re.I),
    agent="operator",
    help_text="open chrome <profile>",
)
def _handle_chrome_open(brain, text: str, low: str, match) -> str:
    from .workstation import open_chrome_profile

    res = open_chrome_profile((match.group(1) or "").strip())
    return f"Right away — {res['detail']}." if res["ok"] else f"Boss, {res['detail']}"


@COMMAND_REGISTRY.register(
    "known_app_open",
    lambda t, low: re.match(r"^(?:open|launch|start)\s+([a-z0-9 ._+-]{2,40})$", low),
    agent="operator",
    help_text="open <app>",
)
def _handle_known_app(brain, text: str, low: str, match) -> str | None:
    from .workstation import APP_ALIASES, open_app

    candidate = match.group(1).strip()
    resolved = brain.memory.resolve_app_alias(candidate)
    if candidate not in APP_ALIASES and resolved == candidate:
        return None
    res = open_app(resolved)
    return f"Right away — {res['detail']}." if res["ok"] else f"Boss, {res['detail']}"
