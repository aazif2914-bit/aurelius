"""Skill Crucible: forge new runtime tools, sandbox-test them, hot-register.

A forged skill is a small Python module in data/skills/ defining
``run(query: str) -> str``. Candidates are executed in a subprocess with a
timeout before registration; registered skills run the same way, so a bad
skill can never hang or crash the host process. Generation uses the
configured LLM when available and a memory-search template otherwise.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

from .config import DATA_DIR

SKILLS_DIR = DATA_DIR / "skills"
REGISTRY_FILE = SKILLS_DIR / "registry.json"
_SANDBOX_TIMEOUT = 25

_TEMPLATE = '''"""Forged skill: {name}."""
import sqlite3
from pathlib import Path


def run(query: str) -> str:
    """Fallback skill: search ZENO memory for the query."""
    db = Path(__file__).resolve().parent.parent / "zeno.db"
    if not db.exists():
        return "No memory database yet, Boss."
    conn = sqlite3.connect(str(db))
    try:
        words = [w for w in (query or "").split() if len(w) > 2][:5]
        if not words:
            return "Give me something to search, Boss."
        likes = " OR ".join("text LIKE ?" for _ in words)
        rows = conn.execute(
            f"SELECT text, source FROM facts WHERE {likes} ORDER BY created_at DESC LIMIT 5",
            tuple(f"%{w}%" for w in words)).fetchall()
    finally:
        conn.close()
    if not rows:
        return "Nothing sourced on that yet, Boss."
    return "\\n".join(f"\\u2022 {{t}} (source: {{s}})" for t, s in rows)
'''


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (name or "skill").lower()).strip("_")
    return (s or "skill")[:40]


def _load_registry() -> dict:
    try:
        return json.loads(REGISTRY_FILE.read_text(encoding="utf-8")) if REGISTRY_FILE.exists() else {}
    except (OSError, ValueError):
        return {}


def _save_registry(reg: dict) -> None:
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_FILE.write_text(json.dumps(reg, indent=2), encoding="utf-8")


def _sandbox_run(path: Path, query: str) -> dict:
    snippet = (
        "import importlib.util,sys;"
        f"spec=importlib.util.spec_from_file_location('skillmod', r'{path}');"
        "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);"
        "print(m.run(sys.argv[1]))"
    )
    try:
        r = subprocess.run([sys.executable, "-c", snippet, query],
                           capture_output=True, text=True, timeout=_SANDBOX_TIMEOUT,
                           cwd=str(SKILLS_DIR))
        return {"ok": r.returncode == 0, "output": (r.stdout or "").strip()[:2000],
                "error": (r.stderr or "").strip()[:500]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "", "error": "sandbox timed out"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "output": "", "error": str(e)[:300]}


def _generate(name: str, description: str, generate) -> str:
    if generate is not None:
        code = generate(name, description) or ""
    else:
        try:
            from .providers.router import call_brain

            prompt = (
                f"Write a small Python module defining run(query: str) -> str that fulfils this skill.\n"
                f"Skill name: {name}\nSkill purpose: {description}\n"
                "Rules: stdlib only, no network, no file writes outside the current directory, "
                "return a short plain-text result. Output only Python code.")
            res = call_brain(prompt, system="You output only valid Python code.")
            code = res.get("content") or ""
            m = re.search(r"```(?:python)?\n(.*?)```", code, re.S)
            if m:
                code = m.group(1)
        except Exception:
            code = ""
    if "def run(" not in code:
        return _TEMPLATE.format(name=name)
    return code


def forge_skill(name: str, description: str, generate=None) -> dict:
    """Generate -> sandbox-test -> register a new runtime skill."""
    slug = _slug(name)
    if not slug:
        return {"ok": False, "detail": "skill name required"}
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    code = _generate(slug, description, generate)
    candidate = SKILLS_DIR / f".candidate_{slug}.py"
    candidate.write_text(code, encoding="utf-8")
    try:
        test = _sandbox_run(candidate, description or slug)
    finally:
        pass
    if not test["ok"]:
        try:
            candidate.unlink(missing_ok=True)
        except Exception:
            pass
        return {"ok": False, "detail": f"sandbox test failed: {test['error'] or test['output']}"}
    dest = SKILLS_DIR / f"{slug}.py"
    candidate.replace(dest)
    registry = _load_registry()
    registry[slug] = {"name": slug, "description": (description or "")[:200],
                      "path": str(dest), "created_at": time.time(),
                      "test_output": test["output"][:200]}
    _save_registry(registry)
    return {"ok": True, "skill": slug, "path": str(dest), "test_output": test["output"][:300]}


def list_skills() -> list[dict]:
    return sorted(_load_registry().values(), key=lambda s: s.get("name", ""))


def run_skill(name: str, query: str) -> dict:
    slug = _slug(name)
    entry = _load_registry().get(slug)
    if not entry:
        return {"ok": False, "detail": f"no forged skill named {slug}"}
    path = Path(entry.get("path") or SKILLS_DIR / f"{slug}.py")
    if not path.exists():
        return {"ok": False, "detail": f"skill file missing: {path}"}
    r = _sandbox_run(path, query or "")
    return {"ok": r["ok"], "skill": slug, "output": r["output"],
            "detail": r["error"] if not r["ok"] else ""}
