"""Local SQLite memory: sourced facts, knowledge items, watchers,
approval queue, automation jobs, audit log. Stdlib only.

Every fact carries its source (URL, file, screen, or Boss) + timestamp so
answers can cite it and the grounding verifier can check against it.
"""
from __future__ import annotations

import hashlib
import sqlite3
import threading
import time
from pathlib import Path

from .config import DATA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'boss',
    topic TEXT NOT NULL DEFAULT '',
    hash TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    external_id TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    UNIQUE(platform, external_id)
);
CREATE TABLE IF NOT EXISTS watchers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    target TEXT NOT NULL,
    cadence_seconds INTEGER NOT NULL DEFAULT 86400,
    cap_per_run INTEGER NOT NULL DEFAULT 10,
    approved INTEGER NOT NULL DEFAULT 0,
    last_run REAL NOT NULL DEFAULT 0,
    UNIQUE(platform, target)
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at REAL NOT NULL,
    decided_at REAL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    every_seconds INTEGER NOT NULL DEFAULT 3600,
    last_run REAL NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS objectives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    objective TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    report TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS objective_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    objective_id INTEGER NOT NULL,
    agent_id TEXT NOT NULL,
    title TEXT NOT NULL,
    command TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'auto',
    approval_kind TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    output TEXT NOT NULL DEFAULT '',
    approval_id INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
"""


def _hash(text: str, source: str) -> str:
    return hashlib.sha256(f"{source}\x00{text.strip().lower()}".encode()).hexdigest()[:32]


class Memory:
    def __init__(self, db_path: Path | None = None):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path or (DATA_DIR / "zeno.db")
        # One-time rename migration (default DB only): carry memory over
        # from the pre-rename database name.
        _legacy = DATA_DIR / "aurelius.db"
        if db_path is None and not self.db_path.exists() and _legacy.exists():
            try:
                import shutil as _sh
                _sh.copyfile(str(_legacy), str(self.db_path))
            except Exception:
                pass
        # check_same_thread=False + RLock (below) lets the threaded dashboard
        # share this connection safely; every public method is serialized.
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self._lock = threading.RLock()
        for _name in ("remember", "recall", "fact_count", "add_knowledge",
                      "knowledge_seen", "knowledge_count", "add_watcher",
                      "list_watchers", "approve_watcher", "touch_watcher",
                      "request_action", "pending_approvals", "decide",
                      "due_jobs", "touch_job", "audit", "recent_audit",
                      "purge_facts", "facts_by_source",
                      "create_objective", "update_objective", "get_objective",
                      "list_objectives", "create_objective_task",
                      "update_objective_task", "list_objective_tasks"):
            _fn = getattr(self, _name)

            def _wrap(fn=_fn):
                def inner(*a, **k):
                    with self._lock:
                        return fn(*a, **k)
                return inner

            setattr(self, _name, _wrap())

    # -- facts ------------------------------------------------------------
    def remember(self, text: str, source: str = "boss", topic: str = "") -> int:
        text = " ".join((text or "").split()).strip()
        if not text:
            return -1
        h = _hash(text, source)
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO facts(text, source, topic, hash, created_at)"
            " VALUES (?,?,?,?,?)", (text, source, topic, h, time.time()))
        self.conn.commit()
        return int(cur.lastrowid or 0) if cur.rowcount else -1

    def recall(self, query: str = "", limit: int = 12) -> list[dict]:
        words = [w for w in (query or "").replace("?", " ").split() if len(w) > 2]
        if words:
            likes = " OR ".join("text LIKE ? OR topic LIKE ?" for _ in words)
            params = []
            for w in words:
                params += [f"%{w}%", f"%{w}%"]
            rows = self.conn.execute(
                f"SELECT * FROM facts WHERE {likes} ORDER BY created_at DESC LIMIT ?",
                (*params, limit)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM facts ORDER BY created_at DESC LIMIT ?",
                (limit,)).fetchall()
        return [dict(r) for r in rows]

    def fact_count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM facts").fetchone()[0])

    # -- knowledge (learned items) ---------------------------------------
    def add_knowledge(self, platform: str, external_id: str, url: str,
                      title: str, body: str) -> bool:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO knowledge(platform, external_id, url, title, body, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (platform, external_id, url, title, body, time.time()))
        self.conn.commit()
        return cur.rowcount > 0

    def knowledge_seen(self, platform: str, external_id: str) -> bool:
        r = self.conn.execute(
            "SELECT 1 FROM knowledge WHERE platform=? AND external_id=?",
            (platform, external_id)).fetchone()
        return r is not None

    def knowledge_count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0])

    # -- watchers ----------------------------------------------------------
    def add_watcher(self, platform: str, target: str, cadence_seconds: int = 86400,
                    cap_per_run: int = 10, approved: bool = False) -> int:
        cur = self.conn.execute(
            "INSERT INTO watchers(platform, target, cadence_seconds, cap_per_run, approved)"
            " VALUES (?,?,?,?,?)"
            " ON CONFLICT(platform, target) DO UPDATE SET"
            " cadence_seconds=excluded.cadence_seconds, cap_per_run=excluded.cap_per_run",
            (platform, target, cadence_seconds, cap_per_run, 1 if approved else 0))
        self.conn.commit()
        return int(cur.lastrowid or 0)

    def list_watchers(self, due_only: bool = False) -> list[dict]:
        now = time.time()
        rows = self.conn.execute("SELECT * FROM watchers ORDER BY id").fetchall()
        out = [dict(r) for r in rows]
        if due_only:
            out = [w for w in out if w["approved"] and now - w["last_run"] >= w["cadence_seconds"]]
        return out

    def approve_watcher(self, watcher_id: int) -> bool:
        cur = self.conn.execute(
            "UPDATE watchers SET approved=1 WHERE id=?", (watcher_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def touch_watcher(self, watcher_id: int) -> None:
        self.conn.execute("UPDATE watchers SET last_run=? WHERE id=?", (time.time(), watcher_id))
        self.conn.commit()

    # -- approvals ---------------------------------------------------------
    IMPORTANT_KINDS = {
        "publish_product", "price_change", "send_message", "payment",
        "purchase", "delete", "post_social", "follow_account",
        "store_write", "watch_enable",
        "desktop_control", "web_action", "macro_run", "phone_action",
        "network_scan", "system_command", "dev_task", "iot_action",
        "purge_execute", "trade_order", "deploy",
    }
    SMALL_KINDS = {"fetch", "draft", "remember", "watch_run", "price_check", "summarize",
                   "workstation_read", "weather", "reminder_set", "web_read"}

    def request_action(self, kind: str, detail: str, payload: str = "{}") -> tuple[bool, int]:
        """Return (executed_now, approval_id). Small kinds execute now."""
        self.audit("zeno", f"action:{kind}", detail)
        if kind in self.IMPORTANT_KINDS:
            cur = self.conn.execute(
                "INSERT INTO approvals(kind, detail, payload, created_at) VALUES (?,?,?,?)",
                (kind, detail, payload, time.time()))
            self.conn.commit()
            return False, int(cur.lastrowid)
        return True, 0

    def pending_approvals(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM approvals WHERE status='pending' ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def decide(self, approval_id: int, approve: bool) -> bool:
        cur = self.conn.execute(
            "UPDATE approvals SET status=?, decided_at=? WHERE id=? AND status='pending'",
            ("approved" if approve else "denied", time.time(), approval_id))
        self.conn.commit()
        if cur.rowcount:
            self.audit("boss", "approve" if approve else "deny", f"approval #{approval_id}")
        return cur.rowcount > 0

    # -- jobs / audit --------------------------------------------------------
    def due_jobs(self) -> list[dict]:
        now = time.time()
        rows = self.conn.execute("SELECT * FROM jobs WHERE enabled=1").fetchall()
        return [dict(r) for r in rows if now - r["last_run"] >= r["every_seconds"]]

    def touch_job(self, job_id: int) -> None:
        self.conn.execute("UPDATE jobs SET last_run=? WHERE id=?", (time.time(), job_id))
        self.conn.commit()

    def audit(self, actor: str, action: str, detail: str = "") -> None:
        self.conn.execute(
            "INSERT INTO audit(actor, action, detail, created_at) VALUES (?,?,?,?)",
            (actor, action, detail, time.time()))
        self.conn.commit()

    def recent_audit(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def purge_facts(self, source: str | None = None, topic: str | None = None) -> int:
        """Delete facts by source/topic (privacy purge). Returns rows removed."""
        clauses, params = [], []
        if source:
            clauses.append("source = ?"); params.append(source)
        if topic:
            clauses.append("topic = ?"); params.append(topic)
        if not clauses:
            return 0
        with self._lock:
            cur = self.conn.execute(
                f"DELETE FROM facts WHERE {' AND '.join(clauses)}", params)
            self.conn.commit()
            n = cur.rowcount
        self.audit("boss", "privacy_purge", f"source={source} topic={topic} rows={n}")
        return int(n or 0)

    def facts_by_source(self) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT source, topic, COUNT(*) AS n FROM facts "
                "GROUP BY source, topic ORDER BY n DESC LIMIT 50").fetchall()
        return [dict(r) for r in rows]

    # -- objectives (Agent Army background jobs) ---------------------------
    def create_objective(self, objective: str) -> int:
        now = time.time()
        cur = self.conn.execute(
            "INSERT INTO objectives(objective, status, created_at, updated_at) VALUES (?,?,?,?)",
            (objective, "queued", now, now))
        self.conn.commit()
        return int(cur.lastrowid or 0)

    def update_objective(self, objective_id: int, status: str, report: str = "") -> None:
        self.conn.execute(
            "UPDATE objectives SET status=?, report=?, updated_at=? WHERE id=?",
            (status, report, time.time(), objective_id))
        self.conn.commit()

    def get_objective(self, objective_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM objectives WHERE id=?", (objective_id,)).fetchone()
        if not row:
            return None
        out = dict(row)
        out["tasks"] = self.list_objective_tasks(objective_id)
        return out

    def list_objectives(self, limit: int = 10) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM objectives ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["tasks"] = self.list_objective_tasks(d["id"])
            out.append(d)
        return out

    def create_objective_task(self, objective_id: int, agent_id: str, title: str,
                              command: str = "", kind: str = "auto", approval_kind: str = "") -> int:
        now = time.time()
        cur = self.conn.execute(
            "INSERT INTO objective_tasks(objective_id, agent_id, title, command, kind,"
            " approval_kind, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (objective_id, agent_id, title, command, kind, approval_kind, now, now))
        self.conn.commit()
        return int(cur.lastrowid or 0)

    def update_objective_task(self, task_id: int, status: str, output: str = "",
                             approval_id: int = 0) -> None:
        self.conn.execute(
            "UPDATE objective_tasks SET status=?, output=?, approval_id=?, updated_at=?"
            " WHERE id=?",
            (status, output[:2000], approval_id, time.time(), task_id))
        self.conn.commit()

    def list_objective_tasks(self, objective_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM objective_tasks WHERE objective_id=? ORDER BY id",
            (objective_id,)).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass
