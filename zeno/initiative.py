"""Local companion requests and evidence for timely suggestions."""
import operator
import subprocess
import re
import time
from datetime import datetime

from .actions import ActionResult
from .private_text import mask_secrets


def attention(memory):
    from .workstation import list_reminders

    now = time.time()
    reminders = [r for r in list_reminders() if not r.get("done")]
    if reminders and reminders[0]["due_at"] <= now + 900:
        item = reminders[0]
        when = "due now" if item["due_at"] <= now else "due at " + time.strftime(
            "%H:%M", time.localtime(item["due_at"]))
        return {"text": f"Reminder {when} — {mask_secrets(item['text'])[:140]}", "view": "reminders"}
    pending = memory.pending_approvals()
    if pending:
        return {"text": f"I’m waiting for your decision on approval #{pending[0]['id']}.", "view": "approvals"}
    for job in memory.list_objectives(limit=4):
        if job["status"] in ("failed", "partial", "interrupted") and now - job["updated_at"] < 86400:
            return {"text": f"Workflow #{job['id']} needs a look. Open Workflows to review its last recorded steps.",
                    "view": "workflows"}
    return None


def suggestion(memory):
    from .config import interaction_settings

    settings = interaction_settings()
    if not settings["suggestions"] or (settings["quiet_nights"] and not 8 <= datetime.now().hour < 22):
        return None
    notice = attention(memory)
    if notice or not settings["learn_routines"]:
        return notice
    from .perception import top_commands
    for item in top_commands(memory):
        if item["count"] >= 4 and item["command"] in ("briefing", "reminders", "watchers", "orders"):
            return {"view": "automation", "text": f"You often use {item['command']}. Set up a schedule?"}
    return None


def welcome(memory):
    from .persona import companion_detail

    hour = datetime.now().hour
    period = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    profile = {}
    for item in memory.companion_details():
        detail = companion_detail(item["text"])
        if detail and detail[0] == item["topic"]:
            profile[detail[0]] = detail[1]
    name = profile.get("name", "")
    hello = f"Good {period}, {name}." if name and len(name) <= 40 else f"Good {period}."
    if project := profile.get("current project"):
        detail = f"Want to pick up {project}?"
    elif memory.recent_turns(limit=1, thread_id=memory.active_conversation()):
        detail = "We can pick up where we left off."
    else:
        detail = "Good to see you. I’m listening."
    return {"title": hello, "detail": detail}


def greeting(memory):
    message = welcome(memory)
    notice = suggestion(memory)
    return f"{message['title']} {notice['text'] if notice else message['detail']}"


def local_request(brain, text):
    from .conversation import active_thread
    from .workstation import add_reminder

    memory = brain.memory
    request = text.strip().rstrip("?!").strip()
    lower = request.lower()
    if lower in ("good morning", "good afternoon", "good evening", "i'm back", "i’m back"):
        return greeting(memory)
    if lower in ("what do you remember about me", "what do you know about me"):
        facts = memory.companion_details()
        if facts:
            return " ".join(item["text"].replace("My ", "Your ", 1) for item in facts)
        return "Your profile is empty. You can tell me your name, current project or goal."
    if lower in ("i'm tired", "i’m tired", "i am tired", "i feel tired"):
        return "Long day? We can pause here. Say “remind me in 10 minutes to take a break” if you’d like a nudge."
    if lower in ("what needs my attention", "what should i do next", "what's next", "what’s next"):
        notice = attention(memory)
        if notice:
            return notice["text"]
        return "No imminent reminders, pending decisions or recent workflow failures on my list."
    if lower in ("where did we leave off", "what were we talking about", "catch me up"):
        for turn in reversed(memory.recent_turns(limit=20, thread_id=active_thread.get())):
            topic = mask_secrets(turn["text"]).strip()
            if topic.lower().rstrip("?!.") not in (lower, "hello", "hi", "hey", "thanks", "i'm back"):
                return f'You said “{topic[:220]}” on {datetime.fromtimestamp(turn["created_at"]):%b %d}.'
        return "There’s no earlier topic in this conversation yet."
    if lower in ("what is my name", "what's my name", "what am i working on", "what is my goal",
                 "what's my goal", "what is my current project"):
        key = "name" if "name" in lower else "goal" if "goal" in lower else "current project"
        for item in memory.companion_details():
            if item["topic"] == key:
                return item["text"].replace("My ", "Your ", 1)
        return f"I don’t have your {key} saved yet."
    if lower in ("what's the time", "what day is it"):
        return datetime.now().strftime("%H:%M" if "time" in lower else "%A, %B %d")
    math = re.fullmatch(r"(?:what is |what's |calculate )?(-?\d{1,12}(?:\.\d{1,8})?)\s*([+*/-]|plus|minus|times|divided by)\s*(-?\d{1,12}(?:\.\d{1,8})?)", lower)
    if math:
        from decimal import Decimal
        a, op, b = Decimal(math[1]), math[2], Decimal(math[3])
        operation = {"+": operator.add, "plus": operator.add, "-": operator.sub, "minus": operator.sub,
                     "*": operator.mul, "times": operator.mul, "/": operator.truediv, "divided by": operator.truediv}[op]
        if operation == operator.truediv and not b:
            return ActionResult("Division by zero is undefined.", "failed")
        return str(operation(a, b))
    reminder = re.fullmatch(r"(?:please )?remind me (?:to (.+?) in|in) (\d{1,4}|one|two|five|ten|fifteen|thirty) (seconds?|minutes?|hours?|days?)(?: to (.+))?", request, re.I)
    if reminder and bool(reminder[1]) != bool(reminder[4]):
        message = reminder[1] or reminder[4]
        if mask_secrets(message) != message:
            return ActionResult("Leave sensitive details out of reminders.", "failed")
        words = {"one": 1, "two": 2, "five": 5, "ten": 10, "fifteen": 15, "thirty": 30}
        duration = int(reminder[2]) if reminder[2].isdigit() else words[reminder[2].lower()]
        seconds = duration * {"s": 1, "m": 60, "h": 3600, "d": 86400}[reminder[3][0].lower()]
        add_reminder(message, seconds)
        return f"I’ll remind you to {message} in {reminder[2]} {reminder[3]}."
    if lower in ("check my project", "check my project for bugs", "check my project and fix it",
                 "check my project, fix what you can and show me the results"):
        from .devtools import code_summarize, git_check
        try:
            git = git_check(".")
        except (OSError, subprocess.TimeoutExpired):
            git = {"detail": "Git unavailable"}
        summary = code_summarize(".")
        parts = [f"Git check — {git.get('detail') or git.get('branch') or 'unavailable'}",
                 f"Project scan — {summary.get('detail') or str(summary.get('total_matching_files', 0)) + ' source files, ' + str(len(summary.get('todos_or_fixmes', []))) + ' TODOs in the sample'}"]
        if "fix" in lower:
            proposal = brain._request_approval("dev_task", "Check the project, repair defects and run tests",
                {"prompt": "Check this project for bugs, fix confirmed defects and run relevant tests. Report results.", "cwd": "."})
            return ActionResult("\n".join(parts + [str(proposal)]), proposal.status, proposal.approval_id)
        return ActionResult("\n".join(parts), "done" if git.get("ok") and summary.get("ok") else "partial")
    return None
