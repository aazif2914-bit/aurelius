"""Dedicated workspace role modes for Zeno (voice & text switchable).

Supports Default, Business/Founder, Trader, School Management/Teachers, and
Student/Study modes. Modes adjust Zeno's focus, Second Brain domain priority,
and prompt guidance — never overriding safety or approval rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import load_settings, _mutates_settings, _read_json, _write_settings, CONFIG_DIR


@dataclass(frozen=True)
class Mode:
    id: str
    label: str
    tagline: str
    domains: tuple[str, ...]
    prompt_hint: str
    quick_commands: tuple[str, ...]


MODES: dict[str, Mode] = {
    "default": Mode(
        id="default",
        label="General",
        tagline="Balanced personal companion, laptop control, smart home, and research.",
        domains=("general", "automation"),
        prompt_hint="",
        quick_commands=("briefing", "business mode", "trader mode", "school mode", "student mode", "brain2"),
    ),
    "business": Mode(
        id="business",
        label="Business",
        tagline="Founder & SMB operations: CRM pipeline, unit economics, marketing, SOPs, and workflows.",
        domains=("business", "ecommerce", "marketing", "automation"),
        prompt_hint=(
            "ACTIVE MODE — BUSINESS & FOUNDER OPS: Think like a sharp operator and business "
            "partner. Prioritize revenue, contribution margin, conversion bottlenecks, CRM follow-ups, "
            "repeatable SOPs, and execution order. Give concrete numbers/checks from provided tools or "
            "Second Brain entries, never fabricate store metrics, and keep publishing/sending/spending "
            "approval-gated. End open-ended strategy answers with one sharp next-action decision."
        ),
        quick_commands=("crm", "deal due", "profit 10 35 2 5", "brain2 list business", "report business", "backup create"),
    ),
    "trader": Mode(
        id="trader",
        label="Trader",
        tagline="Market research, risk sizing, trade journal, and paper backtests (simulation-first).",
        domains=("trading", "business"),
        prompt_hint=(
            "ACTIVE MODE — TRADING DESK: Prioritize capital preservation, position sizing, clear "
            "invalidation (stop loss), reward-to-risk ratio, and disciplined journaling. Live quotes "
            "and backtests are informational/simulation only — never give guaranteed-profit claims and "
            "never place real broker orders without explicit approval. Ask for missing risk inputs "
            "(account size, risk %, stop) before sizing a trade."
        ),
        quick_commands=("risk 10000 1 100 95 112", "journal", "quote BTC", "backtest BTC 9 21", "brain2 list trading", "report trader"),
    ),
    "school": Mode(
        id="school",
        label="School",
        tagline="School management & teachers: circulars, lesson plans, policy Q&A, attendance, and events.",
        domains=("admin", "academics", "events"),
        prompt_hint=(
            "ACTIVE MODE — SCHOOL MANAGEMENT & TEACHERS: Communicate clearly, respectfully, and "
            "organically with staff, students, and parents. Ground school policies, schedules, and "
            "timetables strictly in uploaded/saved documents with [S#] citations — flag missing details "
            "instead of guessing. Keep circulars, notices, and event plans printable and approval-ready."
        ),
        quick_commands=("notices", "circular <title> | <audience> | <body>", "lesson <subject> | <topic> | <grade>", "brain2 list admin", "report school", "backup create"),
    ),
    "student": Mode(
        id="student",
        label="Student",
        tagline="Exam mentor: flashcards, spaced-repetition quizzes, summaries, and assignment tracking.",
        domains=("study", "academics"),
        prompt_hint=(
            "ACTIVE MODE — STUDENT & EXAM MENTOR: Teach clearly step by step instead of just dumping "
            "answers. Break tough concepts into plain examples, check understanding with one focused "
            "diagnostic question, and turn notes/textbooks into flashcards or revision blocks when useful."
        ),
        quick_commands=("cards", "card due", "exams", "exam add <subject> | <title> | <YYYY-MM-DD>", "brain2 list study", "report student"),
    ),
}

MODE_ORDER = ("default", "business", "trader", "school", "student")

_MODE_ALIASES = {
    "default": "default", "normal": "default", "general": "default", "standard": "default", "companion": "default",
    "business": "business", "biz": "business", "founder": "business", "startup": "business",
    "entrepreneur": "business", "company": "business", "ecom": "business", "ecommerce": "business",
    "trader": "trader", "trading": "trader", "market": "trader", "markets": "trader",
    "school": "school", "teacher": "school", "teachers": "school", "admin": "school",
    "principal": "school", "campus": "school", "management": "school",
    "student": "student", "study": "student", "exam": "student", "exams": "student",
    "revision": "student", "tutor": "student",
}

_MODE_SWITCH_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)\s+)?(?:zeno[\s,]+)?(?:please\s+)?"
    r"(?:(?:switch|change|go|set|enter|turn\s+on|activate|enable)\s+(?:to\s+|into\s+|my\s+)?)?"
    r"(default|normal|general|standard|companion|business|biz|founder|startup|entrepreneur|company|"
    r"ecom|ecommerce|trader|trading|market|markets|school|teacher|teachers|admin|principal|campus|"
    r"student|study|exam|exams|revision|tutor)\s+mode$"
    r"|^(?:(?:hey|hi|ok|okay)\s+)?(?:zeno[\s,]+)?(?:mode\s+(?:set\s+)?)(default|normal|general|business|founder|trader|trading|school|teacher|student|study)$"
    r"|^(?:exit|leave|stop)\s+mode$",
    re.I,
)


def resolve_mode(raw: str) -> str | None:
    key = (raw or "").strip().lower()
    return _MODE_ALIASES.get(key)


def get_mode(mode_id: str | None = None) -> Mode:
    if mode_id is None:
        raw = str(load_settings().get("active_mode") or "default")
        mode_id = resolve_mode(raw) or "default"
    return MODES.get(mode_id, MODES["default"])


def active_mode_id() -> str:
    return get_mode().id


@_mutates_settings
def set_active_mode(mode_id: str) -> Mode:
    resolved = resolve_mode(mode_id)
    if not resolved:
        raise ValueError("Choose one of: default, business, trader, school, or student.")
    cfg = _read_json(CONFIG_DIR / "config.json")
    cfg["active_mode"] = resolved
    _write_settings(cfg)
    return MODES[resolved]


def parse_mode_command(text: str) -> str | None:
    """Return target mode id when text is a direct mode-switch command, else None."""
    cleaned = (text or "").strip().rstrip(".!?").strip()
    if not cleaned:
        return None
    m = _MODE_SWITCH_RE.match(cleaned)
    if not m:
        return None
    token = m.group(1) or m.group(2)
    if not token:
        return "default"
    return resolve_mode(token)


def format_mode_status(current: Mode | None = None) -> str:
    cur = current or get_mode()
    lines = [f"Active mode: {cur.label} ({cur.id}) — {cur.tagline}"]
    lines.append("Switch anytime: " + ", ".join(f"`{m} mode`" for m in MODE_ORDER))
    if cur.quick_commands:
        lines.append("Quick commands: " + " | ".join(cur.quick_commands))
    return "\n".join(lines)


def list_modes_payload() -> list[dict]:
    cur_id = active_mode_id()
    return [
        {
            "id": MODES[mid].id,
            "label": MODES[mid].label,
            "tagline": MODES[mid].tagline,
            "domains": list(MODES[mid].domains),
            "quick_commands": list(MODES[mid].quick_commands),
            "active": mid == cur_id,
        }
        for mid in MODE_ORDER
    ]
