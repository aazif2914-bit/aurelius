"""Self-heal sentry: analyse recent failures and propose/queue repairs.

Reads the audit log for repeated failure patterns (chat failures, failed
agent tasks, objective failures), groups them, and — under build autonomy —
queues a dev task to diagnose and fix the top issue through the normal
approval executor. Read-only analysis is available any time via `heal status`.
"""
from __future__ import annotations

import json
import time

_FAILURE_ACTIONS = {"chat_failed", "objective_failed"}


_sentry_state: dict = {"installed": False, "prev_thread": None, "prev_sys": None}


def install_sentry(brain) -> dict:
    """Live exception sentry: unhandled thread/system exceptions are recorded
    to the audit log (actor=heal) so analyze_failures can see them."""
    import sys as _sys
    import threading

    if _sentry_state["installed"]:
        return {"ok": True, "detail": "heal sentry already installed"}
    memory = brain.memory
    prev_thread = threading.excepthook
    prev_sys = _sys.excepthook

    def _record(args):
        try:
            exc = args.exc_value
            memory.audit("heal", "exception",
                         f"{type(exc).__name__}: {str(exc)[:160]}")
        except Exception:
            pass

    def _thread_hook(args):
        _record(args)
        try:
            prev_thread(args)
        except Exception:
            pass

    def _sys_hook(exc_type, exc_value, tb):
        try:
            memory.audit("heal", "exception", f"{exc_type.__name__}: {str(exc_value)[:160]}")
        except Exception:
            pass
        try:
            prev_sys(exc_type, exc_value, tb)
        except Exception:
            pass

    threading.excepthook = _thread_hook
    _sys.excepthook = _sys_hook
    _sentry_state.update({"installed": True, "prev_thread": prev_thread, "prev_sys": prev_sys})
    return {"ok": True, "detail": "heal sentry installed (exceptions will be recorded)"}


def uninstall_sentry() -> dict:
    import sys as _sys
    import threading

    if _sentry_state["installed"]:
        threading.excepthook = _sentry_state["prev_thread"]
        _sys.excepthook = _sentry_state["prev_sys"]
        _sentry_state["installed"] = False
    return {"ok": True, "detail": "heal sentry removed"}


def sentry_status() -> dict:
    return {"installed": bool(_sentry_state["installed"])}


def analyze_failures(memory, limit: int = 300) -> list[dict]:
    rows = memory.recent_audit(limit=limit)
    groups: dict[str, dict] = {}
    for r in rows:
        action = r.get("action") or ""
        if action in _FAILURE_ACTIONS or action == "failed":
            key = f"{r.get('actor')}:{action}"
            g = groups.setdefault(key, {"kind": key, "count": 0, "last_detail": "", "last_at": None})
            g["count"] += 1
            if g["last_at"] is None:
                g["last_detail"] = (r.get("detail") or "")[:200]
                g["last_at"] = r.get("created_at")
    return sorted(groups.values(), key=lambda g: -g["count"])


def heal_status_text(memory) -> str:
    groups = analyze_failures(memory)
    if not groups:
        return "Self-heal clear, Boss — no recent failures in the audit log."
    lines = ["Self-heal report, Boss (recent failure groups):"]
    for g in groups[:8]:
        when = time.strftime("%d %b %H:%M", time.localtime(g["last_at"])) if g["last_at"] else "?"
        lines.append(f"• {g['kind']}: {g['count']}x · last {when} · {g['last_detail'][:120]}")
    return "\n".join(lines)


def propose_repairs(brain) -> str:
    """Queue a dev task for the top failure group (autonomy-aware)."""
    memory = brain.memory
    groups = analyze_failures(memory)
    if not groups:
        return "Self-heal clear, Boss — nothing to repair."
    top = groups[0]
    prompt = (f"Diagnose and fix this recurring ZENO failure: {top['kind']} "
              f"({top['count']} occurrences). Latest detail: {top['last_detail']}. "
              "Reproduce, patch minimally, run the test suite, and summarise.")
    ok_now, aid = memory.request_action(
        "dev_task", f"[self-heal] repair {top['kind']}", json.dumps({"prompt": prompt, "cwd": "."}))
    memory.audit("heal", "repair_queued", f"{top['kind']} approval #{aid}")
    if ok_now:
        return f"Self-heal: repair executed under small-kind policy ({top['kind']})."
    try:
        from .config import autonomy_allows
        if autonomy_allows("build"):
            out = brain.handle(f"approve {aid}")
            return f"Self-heal: repair dev task #{aid} executed under autonomy. {out[:400]}"
    except Exception as e:  # noqa: BLE001
        return f"Self-heal: repair queued as approval #{aid} (auto-run failed: {e})."
    return (f"Self-heal: top failure is {top['kind']} ({top['count']}x). "
            f"Repair queued as approval #{aid} — `approve {aid}` to run it.")
