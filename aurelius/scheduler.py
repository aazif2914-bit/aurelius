"""Lightweight scheduler: runs due account watchers and jobs.

Tick-based (call `tick()` periodically / loop forever with `--daemon`);
no extra threads or cron dependency, so it stays light on small laptops.
"""
from __future__ import annotations

import time

from .config import load_settings
from .learning import learn_youtube_channel, watch_instagram_account


def run_watcher(memory, watcher: dict) -> dict:
    caps = load_settings().get("watch_caps") or {}
    target = watcher["target"]
    if watcher["platform"] == "youtube":
        cap = min(watcher.get("cap_per_run") or 10, caps.get("youtube_per_run", 10))
        res = learn_youtube_channel(memory, target, cap=cap)
    elif watcher["platform"] == "instagram":
        cap = min(watcher.get("cap_per_run") or 20, caps.get("instagram_per_run", 20))
        # Logged-in browser profile first (sees what the public web cannot);
        # falls back to the public-page watcher when no session exists.
        from .browser_profile import has_session, scrape_account
        if has_session():
            res = scrape_account(memory, target, cap=cap)
            if not res.get("ok"):
                res = watch_instagram_account(memory, target, cap=cap)
        else:
            res = watch_instagram_account(memory, target, cap=cap)
    elif watcher["platform"] == "phone":
        from .phone import relay_notifications
        res = relay_notifications(memory, limit=cap)
    else:
        res = {"skipped": watcher["platform"]}
    memory.touch_watcher(watcher["id"])
    memory.audit("scheduler", f"watch:{watcher['platform']}", target)
    return res


def tick(memory) -> list[dict]:
    results = []
    # Due reminders surface once, then are marked done.
    try:
        from .workstation import due_reminders, mark_reminders_done
        due = due_reminders()
        for r in due:
            results.append({"reminder": r["text"], "due_at": r["due_at"]})
            memory.audit("scheduler", "reminder_due", r["text"])
        if due:
            mark_reminders_done(due)
    except Exception:
        pass
    for w in memory.list_watchers(due_only=True):
        try:
            results.append({"watcher": w["id"], "platform": w["platform"],
                            "target": w["target"], "result": run_watcher(memory, w)})
        except Exception as e:  # noqa: BLE001 - one bad watcher must not kill the tick
            memory.touch_watcher(w["id"])
            results.append({"watcher": w["id"], "error": str(e)[:300]})
    for j in memory.due_jobs():
        memory.touch_job(j["id"])
        results.append({"job": j["name"], "ran": True})
    return results


def daemon(memory, interval_s: int = 60) -> None:
    from .persona import SYSTEM_PROMPT  # noqa: F401  (kept for symmetry/debug)

    print("AURELIUS scheduler running. Ctrl+C to stop.")
    while True:
        for r in tick(memory):
            print(f"[scheduler] {r}")
        time.sleep(interval_s)
