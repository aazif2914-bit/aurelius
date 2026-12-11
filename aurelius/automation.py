"""Automation upgrades: natural-language schedules, trigger rules,
memory consolidation, morning routine.

Schedules are interval-based (the scheduler tick model): "every morning
8am briefing" becomes a daily job; "every 2 hours run watchers" etc.
Rules are simple when/then pairs checked on each tick (file changes,
reminder dues, competitor price drops stored as facts).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .config import DATA_DIR, load_settings

RULES_FILE = DATA_DIR / "rules.json"
MORNING_STAMP = DATA_DIR / "morning_last.txt"
CONSOLIDATE_STAMP = DATA_DIR / "consolidated_last.txt"

_COMMAND_HINTS = ("briefing", "run watchers", "proactive", "screen", "weather",
                  "store status", "orders")


def parse_schedule(text: str) -> dict | None:
    """Parse 'every morning [at 8am] <command>', 'every 2 hours <command>',
    'every day <command>' -> {every_seconds, command, label} or None."""
    t = (text or "").strip().lower()
    command = None
    every = None
    m = re.match(r"every\s+morning.*?(?:briefing|run watchers|proactive|weather|orders)?\s*$", t)
    candidate_cmds = ["run watchers", "proactive", "weather", "orders", "store status", "briefing"]
    for c in candidate_cmds:
        if c in t:
            command = c
            break
    if "every morning" in t or "every day" in t or "daily" in t:
        every = 86400
    else:
        mm = re.search(r"every\s+(\d+)\s*(minutes?|hours?|mins?|hrs?)\b", t)
        if mm:
            n = int(mm.group(1))
            unit = mm.group(2)
            every = n * (60 if unit.startswith("min") else 3600)
            rest = t[mm.end():].strip(" :,-")
            # command = known hint found later in text, else the tail itself
            for c in candidate_cmds:
                if c in rest:
                    command = c
                    break
            if command is None and rest:
                command = rest
    if every and command:
        return {"every_seconds": every, "command": command,
                "label": f"every {every}s: {command}"}
    if every and "briefing" in t:
        return {"every_seconds": every, "command": "briefing",
                "label": f"every {every}s: briefing"}
    return None


def add_schedule(memory, text: str) -> dict:
    parsed = parse_schedule(text)
    if not parsed:
        return {"ok": False, "detail": "could not parse — try: "
                                       "'every morning briefing' or "
                                       "'every 2 hours run watchers'"}
    cur = memory.conn.execute(
        "INSERT INTO jobs(kind, name, every_seconds) VALUES ('scheduled_command', ?, ?)",
        (f"cmd:{parsed['command']}", parsed["every_seconds"]))
    memory.conn.commit()
    return {"ok": True, "job_id": int(cur.lastrowid or 0), **parsed}


def list_schedules(memory) -> list[dict]:
    rows = memory.conn.execute("SELECT * FROM jobs ORDER BY id").fetchall()
    return [dict(r) for r in rows]


# ── rules ──────────────────────────────────────────────────────────────────

def load_rules() -> list[dict]:
    try:
        return json.loads(RULES_FILE.read_text(encoding="utf-8")) \
            if RULES_FILE.exists() else []
    except Exception:
        return []


def save_rules(rules: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RULES_FILE.write_text(json.dumps(rules, indent=2), encoding="utf-8")


def add_rule(when: str, command: str) -> dict:
    rules = load_rules()
    rule = {"when": when.strip(), "command": command.strip(), "created_at": time.time()}
    rules.append(rule)
    save_rules(rules)
    return rule


_WHEN_FILE_RE = re.compile(r"file changes in (.+)$", re.I)
_WHEN_PRICE_RE = re.compile(r"price below ([\d.]+) for (.+)$", re.I)


def check_rules(memory, brain=None) -> list[dict]:
    """Evaluate rules; execute command via brain when given. Returns fired."""
    fired = []
    for rule in load_rules():
        when = rule.get("when", "")
        hit = False
        mf = _WHEN_FILE_RE.search(when)
        if mf:
            from .perception import scan_folder
            r = scan_folder(mf.group(1).strip())
            hit = bool(r.get("ok") and (r["new"] or r["changed"]))
        else:
            mp = _WHEN_PRICE_RE.search(when)
            if mp:
                hit = _price_below(memory, mp.group(2).strip(), float(mp.group(1)))
        if hit:
            result = ""
            if brain is not None:
                try:
                    result = brain.handle(rule.get("command", ""))[:200]
                except Exception as e:  # noqa: BLE001
                    result = f"error: {e}"
            memory.audit("rules", "fired", f"{when} -> {rule.get('command')}")
            fired.append({"when": when, "command": rule.get("command", ""),
                          "result": result})
    return fired


def _price_below(memory, needle: str, threshold: float) -> bool:
    import re as _re
    best = None
    for f in memory.recall(needle, limit=20):
        nums = [float(x.replace(",", "")) for x in
                _re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+", f["text"])]
        for n in nums:
            if best is None or n < best:
                best = n
    return best is not None and best < threshold


# ── memory consolidation (nightly extractive summaries) ────────────────────

def consolidate_memory(memory, min_facts: int = 6) -> dict:
    """Summarize raw facts per topic into clean summary facts (source tag
    'consolidation'), so recall returns signal instead of transcript noise."""
    rows = memory.recall("", limit=500)
    by_topic: dict[str, list[str]] = {}
    for f in rows:
        if f.get("source") == "consolidation":
            continue
        by_topic.setdefault(f.get("topic") or "general", []).append(f["text"])
    made = 0
    for topic, texts in by_topic.items():
        if len(texts) < min_facts:
            continue
        # Extractive: longest factual sentences, deduped, capped.
        ranked = sorted(set(texts), key=lambda s: -len(s))[:4]
        summary = f"Summary[{topic}]: " + " ".join(ranked)
        if memory.remember(summary, source="consolidation", topic=f"summary:{topic}"):
            made += 1
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONSOLIDATE_STAMP.write_text(str(time.time()), encoding="utf-8")
    memory.audit("consolidation", "run", f"summaries={made}")
    return {"ok": True, "summaries": made, "topics": len(by_topic)}


def consolidation_due(interval_s: float = 86400) -> bool:
    try:
        last = float(CONSOLIDATE_STAMP.read_text(encoding="utf-8"))
        return time.time() - last >= interval_s
    except Exception:
        return True


# ── morning routine ────────────────────────────────────────────────────────

def morning_settings() -> dict:
    cfg = load_settings()
    return {"enabled": bool(cfg.get("morning_routine")),
            "time": str(cfg.get("morning_time") or "08:00")}


def morning_due(now: float | None = None) -> bool:
    st = morning_settings()
    if not st["enabled"]:
        return False
    now = time.time() if now is None else now
    lt = time.localtime(now)
    try:
        hh, mm = (int(x) for x in st["time"].split(":"))
    except Exception:
        hh, mm = 8, 0
    if (lt.tm_hour, lt.tm_min) < (hh, mm):
        return False
    try:
        last = float(MORNING_STAMP.read_text(encoding="utf-8"))
        if time.localtime(last)[:3] == lt[:3]:
            return False
    except Exception:
        pass
    return True


def mark_morning_done() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MORNING_STAMP.write_text(str(time.time()), encoding="utf-8")


def run_morning_routine(memory, speak: bool = False) -> dict:
    from .brief import build_briefing

    text = build_briefing(memory)
    mark_morning_done()
    out = {"ok": True, "briefing": text[:500]}
    cfg = load_settings()
    if speak or cfg.get("morning_voice"):
        try:
            from .voice import speak as voice_speak
            first = ". ".join(text.split(". ")[:3])
            out["spoken"] = bool(voice_speak(first).get("ok"))
        except Exception:
            out["spoken"] = False
    blk = cfg.get("telegram") or {}
    if blk.get("bot_token") and blk.get("chat_id"):
        try:
            from .phone import send_telegram
            out["telegram"] = bool(send_telegram(text[:1500]).get("ok"))
        except Exception:
            out["telegram"] = False
    memory.audit("routine", "morning", f"spoken={out.get('spoken')} telegram={out.get('telegram')}")
    return out
