"""Master orchestrator: one objective -> planned agent tasks -> reviewed run.

The planner is deterministic (keyword routing over the objective text) so it
works offline and is fully testable; execution reuses the Brain's existing
commands, so every side effect keeps the Brain's normal approval tiers.
Publish/send/deploy steps are queued through Memory.request_action and never
auto-run. Trader work is the paper simulator only. After execution the
Critic verifies numbers against sources, the Evolver stores improvement
proposals as sourced facts, and the Guardian records the approval state.
"""
from __future__ import annotations

import json
import re
import time

from .agents import AGENTS, AGENT_BY_ID, DEPARTMENTS, agents_by_department
from .grounding import verify

MAX_TASKS = 12


def _subject(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("|", "-")).strip()[:90] or "the objective"


def build_plan(objective: str) -> list[dict]:
    text = (objective or "").strip()
    low = text.lower()
    subject = _subject(text)
    numbers = re.findall(r"\d+(?:\.\d+)?", text)
    urls = re.findall(r"https?://\S+", text)
    tasks: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    def add(agent_id, title, command=None, kind="auto", approval_kind=None, payload=None):
        key = (agent_id, title, kind)
        if key in seen:
            return
        seen.add(key)
        tasks.append({
            "agent_id": agent_id, "title": title, "command": command,
            "kind": kind, "approval_kind": approval_kind, "payload": payload or {},
        })

    def has(*phrases):
        return any(p in low for p in phrases)

    # Memory always goes first: recall context before anyone acts.
    add("memory", "Recall sourced context", f"memory about {subject}")

    if has("research", "competitor", "market", "trend", "scout", "rival", "opportunit"):
        add("researcher", "Scout sourced evidence", f"scout {subject}")
    if has("trad", "stock", "crypto", "portfolio", "invest"):
        add("trader", "Review paper portfolio (simulation only)", "paper portfolio")

    software = has("build", "code", "bug", "fix", "deploy", "software", "tool")
    if software or has("website", "landing page", "web page"):
        add("architect", "Summarise codebase and plan the build", "code summary .")
    if has("website", "landing page", "web page", "site"):
        add("creator", "Forge draft site page", f"site forge {subject}")
    if software:
        add("builder", "Dev task via OpenCode (approval-gated)", None, kind="approval",
            approval_kind="dev_task", payload={"prompt": text[:500], "cwd": "."})

    if has("video", "reel", "content", "script", "promo"):
        add("creator", "Create promo reel draft", f"promo reel {subject}")
    if "listing" in low:
        add("creator", "Draft grounded listing", f"draft listing {subject}")

    if has("store", "order", "business", "brief", "morning", "daily ops"):
        add("operator", "Morning briefing", "briefing")
        add("operator", "Store pulse", "store status")
    if has("supplier", "lead", "client", "customer"):
        add("sales", "Supplier vault review", "supplier list")
    if has("grow", "growth", "audience", "follower", "campaign", "traffic", "ads", "ad plan"):
        if len(numbers) >= 2:
            cmd = f"ad plan {numbers[0]} {numbers[1]}" + (f" {numbers[2]}" if len(numbers) > 2 else "")
        else:
            cmd = "intel"
        add("marketer", "Campaign / growth plan", cmd)

    # Side-effecting steps: queued for approval, never auto-run.
    if has("publish") and has("instagram", "post", "social", "reel"):
        add("creator", "Publish post (approval required)", None, kind="approval",
            approval_kind="post_social",
            payload={"caption": text[:300], "image_url": urls[0] if urls else "", "video_url": ""})
    elif has("publish", "push live", "list product", "put online"):
        add("creator", "Publish listing (approval required)", None, kind="approval",
            approval_kind="publish_product",
            payload={"name": subject, "title": subject, "description": text[:500],
                     "regular_price": numbers[0] if numbers else ""})
    if has("send", "email", "whatsapp", "telegram", "outreach"):
        channel = "email" if "email" in low else "whatsapp" if "whatsapp" in low else "telegram"
        payload = {"channel": channel, "text": text[:300]}
        if channel == "email":
            payload.update({"to": "", "subject": subject, "body": text[:500]})
        add("sales", "Send outreach/message (approval required)", None, kind="approval",
            approval_kind="send_message", payload=payload)

    add("guardian", "Policy check on approvals and limits", "approvals", kind="internal")
    add("critic", "Review outputs and verify numbers", None, kind="internal")
    add("evolver", "Propose improvements from findings", None, kind="internal")
    return tasks[:MAX_TASKS]


def _run_critic(memory, objective: str, results: list[dict]) -> dict:
    done = sum(1 for r in results if r["status"] == "done")
    failed = sum(1 for r in results if r["status"] == "failed")
    queued = sum(1 for r in results if r["status"] == "queued")
    sources = [objective] + [str(f.get("text") or "") for f in memory.recall(objective, limit=10)]
    combined = "\n".join(r.get("output") or "" for r in results)
    ok, problems = verify(combined, "\n".join(sources))
    score = round(10 * done / max(1, done + failed)) if (done + failed) else 10
    if problems:
        score = max(0, score - 2)
    memory.audit("critic", "review", f"score {score}/10 · unverified numbers: {len(problems)}")
    return {"score": score, "problems": problems, "done": done, "failed": failed, "queued": queued}


def _run_evolver(memory, objective: str, results: list[dict], critic: dict) -> list[str]:
    proposals: list[str] = []
    for r in results:
        if r["status"] == "failed":
            name = AGENT_BY_ID[r["agent_id"]].name
            proposals.append(f"Add a fallback or retry for {name} task '{r['title']}' after its failure "
                             f"in objective '{objective[:60]}'.")
    if critic["queued"]:
        proposals.append(f"Review the {critic['queued']} queued approval(s) from this objective and "
                         "tighten the publish/send/deploy checklist before the next run.")
    if critic["problems"]:
        proposals.append("Require sourced numbers before reporting Trader/Marketer figures "
                         "(critic found unverified numbers).")
    if not proposals:
        proposals.append("No upgrades proposed: objective completed within policy; keep current agent routing.")
    for proposal in proposals:
        memory.remember(proposal, source="evolver", topic="improvement")
        memory.audit("evolver", "proposal", proposal[:200])
    return proposals


def _format_report(objective, plan, results, critic=None, proposals=None, guardian=None, dry=False):
    lines = [f"Objective: {objective}"]
    if dry:
        lines.append(f"\nPlan ({len(plan)} tasks) — dry run, nothing executed:")
        for t in plan:
            agent = AGENT_BY_ID[t["agent_id"]]
            route = (f"auto: {t['command']}" if t["kind"] == "auto"
                     else f"approval ({t['approval_kind']})" if t["kind"] == "approval"
                     else "internal review")
            lines.append(f"• [{agent.department}] {agent.name}: {t['title']} — {route}")
        lines.append("\nRun it for real with `objective <goal>` (same text).")
        return "\n".join(lines)
    lines.append("\nRun results:")
    by_key = {(r["agent_id"], r["title"]): r for r in results}
    for t in plan:
        agent = AGENT_BY_ID[t["agent_id"]]
        r = by_key.get((t["agent_id"], t["title"]))
        if t["kind"] == "internal":
            lines.append(f"• [{agent.department}] {agent.name}: {t['title']} — internal step done")
        elif r is None:
            lines.append(f"• [{agent.department}] {agent.name}: {t['title']} — skipped")
        else:
            mark = {"done": "✓", "queued": "•", "failed": "✗"}[r["status"]]
            lines.append(f"{mark} [{agent.department}] {agent.name}: {t['title']} — {r['status']}")
            if r["status"] == "queued":
                lines.append(f"    Approval #{r.get('approval_id')} waiting in Approvals.")
    if critic is not None:
        lines.append(f"\nCritic: {critic['score']}/10"
                     + (f" · unverified numbers: {', '.join(critic['problems'][:4])}" if critic["problems"] else " · numbers sourced"))
    if proposals:
        lines.append("Evolver proposals:")
        lines += [f"• {p}" for p in proposals]
    if guardian is not None:
        lines.append(f"Guardian: approvals pending {guardian['before']} → {guardian['after']} this run. "
                     "Publish/send/deploy steps never auto-run; Trader is paper-simulation only.")
    return "\n".join(lines)


def run_objective(brain, objective: str, execute: bool = True) -> str:
    memory = brain.memory
    text = (objective or "").strip()
    if not text:
        return "Give me an objective, Boss — e.g. `objective research competitors and draft a listing for Widget`."
    memory.audit("orchestrator", "objective_received", text[:200])
    plan = build_plan(text)
    if not execute:
        return _format_report(text, plan, [], dry=True)

    pending_before = len(memory.pending_approvals())
    memory.audit("guardian", "check", f"pending approvals before objective: {pending_before}")
    results: list[dict] = []
    for task in plan:
        if task["kind"] == "internal":
            continue
        agent = AGENT_BY_ID[task["agent_id"]]
        if task["kind"] == "approval":
            ok_now, aid = memory.request_action(
                task["approval_kind"],
                f"[{agent.name}] {task['title']} — objective: {text[:140]}",
                json.dumps(task["payload"]))
            status = "done" if ok_now else "queued"
            output = "Executed immediately (small-kind policy)." if ok_now else f"Approval #{aid} waiting."
            memory.audit(agent.id, status, task["title"])
            results.append({**task, "status": status, "output": output, "approval_id": aid})
            continue
        try:
            out = brain.handle(task["command"] or "")
            memory.audit(agent.id, "run", task["title"])
            results.append({**task, "status": "done", "output": (out or "")[:600]})
        except Exception as e:  # noqa: BLE001 - one failed task must not kill the objective
            memory.audit(agent.id, "failed", f"{task['title']}: {str(e)[:160]}")
            results.append({**task, "status": "failed", "output": f"Failed: {e}"[:300]})

    critic = _run_critic(memory, text, results)
    proposals = _run_evolver(memory, text, results, critic)
    guardian = {"before": pending_before, "after": len(memory.pending_approvals())}
    memory.audit("guardian", "check", f"pending approvals after objective: {guardian['after']}")
    memory.remember(
        f"Objective '{text[:140]}' — {critic['done']} done, {critic['queued']} queued for approval, "
        f"{critic['failed']} failed. Critic score {critic['score']}/10.",
        source="orchestrator", topic="objective")
    return _format_report(text, plan, results, critic, proposals, guardian)


def agent_status(memory) -> dict:
    """Real per-agent status derived from the audit log (no invented activity)."""
    rows = memory.recent_audit(limit=500)
    stats: dict[str, dict] = {}
    for agent in AGENTS:
        mine = [r for r in rows if r.get("actor") == agent.id]
        runs = sum(1 for r in mine if r.get("action") in ("run", "done"))
        queued = sum(1 for r in mine if r.get("action") == "queued")
        failed = sum(1 for r in mine if r.get("action") == "failed")
        if mine and mine[0].get("action") == "queued":
            status = "queued"
        elif mine and mine[0].get("action") == "failed":
            status = "attention"
        elif runs:
            status = "active"
        else:
            status = "idle"
        stats[agent.id] = {
            "id": agent.id, "name": agent.name, "mission": agent.mission,
            "department": agent.department, "status": status,
            "runs": runs, "queued": queued, "failed": failed,
            "last_run": mine[0]["created_at"] if mine else None,
        }
    departments = [{
        "id": d.id, "number": d.number, "name": d.name, "tagline": d.tagline,
        "agents": [stats[a.id] for a in agents_by_department(d.id)],
    } for d in DEPARTMENTS]
    recent = [{"objective": r.get("detail") or "", "at": r.get("created_at")}
              for r in rows if r.get("actor") == "orchestrator" and r.get("action") == "objective_received"][:5]
    return {"departments": departments, "recent_objectives": recent,
            "pending_approvals": len(memory.pending_approvals())}


def agents_status_text(memory) -> str:
    status = agent_status(memory)
    lines = ["Agent Army, Boss — twelve agents, six departments plus central staff:"]
    for dept in status["departments"]:
        lines.append(f"\n{dept['number']} {dept['name']} — {dept['tagline']}")
        for a in dept["agents"]:
            if a["runs"] or a["queued"] or a["failed"]:
                when = time.strftime("%d %b %H:%M", time.localtime(a["last_run"])) if a["last_run"] else "?"
                detail = f"{a['status']} · {a['runs']} run(s), {a['queued']} queued, {a['failed']} failed · last {when}"
            else:
                detail = "idle · no runs yet"
            lines.append(f"• {a['name']}: {detail}")
    lines.append("\nGive me one objective with `objective <goal>` and I'll plan, assign, execute and review it.")
    return "\n".join(lines)
