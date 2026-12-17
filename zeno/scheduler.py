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
        cap = max(1, min(int(watcher.get("cap_per_run") or 10), int(caps.get("phone_per_run", 10))))
        res = relay_notifications(memory, limit=cap)
    else:
        res = {"skipped": watcher["platform"]}
    memory.touch_watcher(watcher["id"])
    memory.audit("scheduler", f"watch:{watcher['platform']}", target)
    return res


def tick(memory, brain=None) -> list[dict]:
    results = []
    # Due reminders remain available until explicitly acknowledged.
    from .workstation import due_reminders

    results.extend({"reminder": r["text"], "due_at": r["due_at"]} for r in due_reminders())
    for j in memory.due_jobs():
        if (brain is None and j["kind"] == "scheduled_command") or not memory.claim_job(j):
            continue
        entry = {"job": j["name"], "ran": True}
        # Scheduled natural-language commands execute through the brain.
        if brain is not None and j.get("kind") == "scheduled_command" \
                and str(j.get("name", "")).startswith("cmd:"):
            try:
                from .actions import run_background_action

                outcome = run_background_action(brain, j["name"][4:])
                entry.update(status=outcome.status, result=outcome[:300])
            except Exception as e:  # noqa: BLE001
                entry.update(status="failed", result=f"error: {e}")
        if "status" in entry:
            memory.audit("scheduler", "scheduled_command", f"Job #{j['id']} — {entry['status']}")
        results.append(entry)
    # Automation: rules, morning routine, nightly consolidation.
    try:
        from .automation import check_rules, consolidation_due, consolidate_memory
        from .automation import morning_due, run_morning_routine
        for fired in check_rules(memory, brain=brain):
            results.append({"rule_fired": fired})
        if morning_due():
            results.append({"morning_routine": run_morning_routine(memory, brain=brain)})
        if consolidation_due():
            results.append({"consolidation": consolidate_memory(memory)})
    except Exception as e:  # noqa: BLE001 - log and continue to watchers
        detail = str(e)[:300]
        try:
            memory.audit("scheduler", "automation_error", detail)
        except Exception:
            pass
        results.append({"automation_error": detail})
    for w in memory.list_watchers(due_only=True):
        try:
            results.append({"watcher": w["id"], "platform": w["platform"],
                            "target": w["target"], "result": run_watcher(memory, w)})
        except Exception as e:  # noqa: BLE001 - one bad watcher must not kill the tick
            memory.touch_watcher(w["id"])
            results.append({"watcher": w["id"], "error": str(e)[:300]})
    return results


def daemon(memory, interval_s: int = 60, brain=None) -> None:
    print("ZENO scheduler running. Ctrl+C to stop.")
    while True:
        for r in tick(memory, brain=brain):
            print(f"[scheduler] {r}")
        time.sleep(interval_s)
