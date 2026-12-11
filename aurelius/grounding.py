"""Grounded answering: cite sources or abstain; verify numbers before speaking.

This is the anti-hallucination layer. It is deliberately strict and pure
so it can be unit-tested without any model.
"""
from __future__ import annotations

import re

ABSTAIN = "I don't have a source for that, Boss. Say the word and I'll go fetch one."

_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d+")


def sources_block(sources: list[dict]) -> str:
    """Render sources as a citable block: [S1] text (source: ...)"""
    lines = []
    for i, s in enumerate(sources, 1):
        text = str(s.get("text") or s.get("title") or "").strip()
        if not text:
            continue
        lines.append(f"[S{i}] {text} (source: {s.get('source') or s.get('url') or 'memory'})")
    return "\n".join(lines)


def numbers_in(text: str) -> set[str]:
    out = set()
    for m in _NUMBER_RE.findall(text or ""):
        out.add(m.replace(",", ""))
        out.add(m)
    return out


def verify(answer: str, sources_text: str) -> tuple[bool, list[str]]:
    """Check numeric claims in `answer` against `sources_text`.

    Returns (ok, problems). Pure arithmetic answers should pass their
    inputs in sources_text; anything else numeric and unsourced fails.
    """
    problems = []
    src_nums = numbers_in(sources_text)
    # Normalize: treat 1,299 == 1299
    src_norm = {n.replace(",", "") for n in src_nums}
    for n in numbers_in(answer):
        if n.replace(",", "") not in src_norm:
            problems.append(f"unverified number: {n}")
    return (not problems), problems


def compose_grounded_reply(raw_answer: str, sources: list[dict]) -> str:
    """Post-process a model answer: leak/empty/abstain discipline."""
    text = (raw_answer or "").strip()
    if not text:
        return ABSTAIN
    from .persona import is_persona_leak  # local import: avoid cycle

    if is_persona_leak(text):
        return ABSTAIN
    block = sources_block(sources)
    if sources:
        ok, _ = verify(text, block + "\n" + "\n".join(
            str(s.get("text") or "") for s in sources))
        if not ok and _NUMBER_RE.search(text):
            # Numbers that cannot be traced to sources must not be spoken
            # as fact. Keep the answer but flag it for Boss.
            return text + "\n\n(Boss — some numbers above aren't in my sources; verify before relying on them.)"
        return text
    # No sources at all: only conversational replies are allowed through.
    lower = text.lower()
    conversational = any(k in lower for k in (
        "standing by", "at your service", "hello", "hi boss", "ready",
        "how can i help", "what's our next move", "good morning"))
    return text if conversational else ABSTAIN
