"""Best-effort credential filtering at the provider boundary."""
from __future__ import annotations
import re

_SECRET = re.compile(
    r"""(?ix)
    \b(?:sk-(?:proj-)?[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9_]{15,}|github_pat_[a-z0-9_]{15,}|
          xox[baprs]-[a-z0-9-]{12,}|AKIA[A-Z0-9]{16})\b
    |(?<=\bBearer\s)[a-z0-9._~+/=-]{12,}
    |\b(?:password|api[\s_-]*key|access[\s_-]*token|otp)\s*(?:[:=]|\bis\b)\s*["']?[^\s"';,]{4,}
    """
)
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def _card(value: str) -> bool:
    digits = [int(n) for n in value if n.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    values = [n * (2 if i % 2 else 1) for i, n in enumerate(reversed(digits))]
    return sum(n - 9 if n > 9 else n for n in values) % 10 == 0


def mask_secrets(value: str) -> str:
    value = _SECRET.sub("[credential hidden]", value)
    return _CARD.sub(lambda match: "[card hidden]" if _card(match[0]) else match[0], value)
