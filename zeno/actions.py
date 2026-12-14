"""Action outcomes shared by command, approval and workflow entry points."""
from __future__ import annotations

import re


class ActionResult(str):
    """Retain the text interface for terminal and speech callers."""

    def __new__(cls, message: str, status: str, approval_id: int = 0):
        result = super().__new__(cls, message)
        result.status = status
        result.approval_id = approval_id
        return result


def action_result(reply: str) -> ActionResult:
    if isinstance(reply, ActionResult):
        return reply
    text = str(reply or "")
    main = text.split("\n", 1)[0].lower()
    approval = re.search(r"\bapproval #(\d+) (?:needed|required|waiting|queued)", main)
    if not approval:
        approval = re.search(r"\bqueued (?:it )?as approval #(\d+)", main)
    if approval:
        return ActionResult(text, "waiting_approval", int(approval[1]))
    if (not text or main.startswith(("boss:", "usage:", "no pending approval"))
            or re.search(r"\b(?:failed|unavailable|not configured|could not)\b", main)):
        return ActionResult(text or "The action returned no result.", "failed")
    return ActionResult(text, "done")


def requires_local_review(text: str) -> bool:
    return bool(re.match(
        r"^(?:approve|deny)\s|^autonomy\s+\S+\s|^screen\s+watch\s+on\b", text.strip(), re.I))


def run_background_action(brain, command: str) -> ActionResult:
    from .conversation import private_input
    from .ears import strip_leading_wake_word

    _, unprefixed = strip_leading_wake_word(command.strip())
    if private_input(command) or requires_local_review(unprefixed):
        return ActionResult("This command requires a local user.", "failed")
    return action_result(brain.handle(command))


AUTO_ACTIONS = {
    "post_social": "publish",
    "publish_product": "publish",
    "send_message": "send",
    "dev_task": "build",
    "site_build": "build",
    "deploy": "deploy",
    "store_write": "deploy",
    "trade_order": "trade",
}
