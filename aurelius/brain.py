"""AURELIUS brain: grounded conversation + Boss commands.

Factual answers are composed from retrieved memory/screen/tool sources
and verified; when sources are missing the brain abstains or fetches.
Small reversible actions run automatically; important actions go to the
approvals queue (memory.request_action enforces the tiers).
"""
from __future__ import annotations

import json
import re

from .brief import build_briefing
from .config import load_settings
from .ecommerce import competitor_price, make_listing, profit, scout, store_status
from .grounding import ABSTAIN, compose_grounded_reply, sources_block
from .keys_hub import status_lines, test_keys
from .learning import (learn_instagram_post, learn_youtube_channel,
                       learn_youtube_video, watch_instagram_account)
from .memory import Memory
from .persona import SYSTEM_PROMPT
from .providers.base import ProviderError
from .providers.router import call_brain
from .screen import describe_screen
from .scheduler import run_watcher

HELP = """Commands:
  hi / anything            chat (grounded)
  what do you see?         screen awareness
  remember: <fact>         store a sourced fact
  memory about <topic>     recall sourced facts
  learn <youtube-url>      ingest one video
  learn channel <url>      ingest a whole YouTube channel (capped)
  ingest <instagram-url>   ingest one IG post/reel link
  instagram login          open browser, YOU log in (watch accounts)
  instagram status         browser-session + Meta-API connection status
  instagram connect        guided steps to connect YOUR business IG (Meta API)
  instagram media          list your connected account's recent media
  instagram post <url> | <caption>  queue a post to YOUR IG (approval-gated)
  watch youtube <url>      queue whole-channel watcher (approval-gated)
  watch instagram <handle> queue whole-account watcher (approval-gated)
  watchers                 list watchers
  run watchers             run due watchers now
  approvals                pending important actions
  approve <id> / deny <id> decide
  briefing                 company morning briefing
  profit <cost> <price> [fees] [shipping]
  store status             WooCommerce pulse
  competitor <url>         competitor price (from page)
  scout <query>            web product/market scouting
  draft listing <title> | <price>   grounded draft (approval to publish)
  keys status / keys test / keys set <provider> <key>
  voice list / voice set <profile> / voice setup / voice on|off / voice test / voice say <text>
  autostart on|off|status        start AURELIUS automatically at login
  ask <question>           grounded Q&A over memory
  help / exit"""


class Brain:
    def __init__(self, memory: Memory | None = None):
        self.memory = memory or Memory()
        self.voice_on = False
        self.voice_profile: str | None = None

    # -- grounded chat ------------------------------------------------------
    def chat(self, user_text: str, use_screen: bool = False) -> str:
        sources = self.memory.recall(user_text, limit=10)
        screen_text = ""
        if use_screen:
            try:
                scr = describe_screen("Describe anything important visible on screen.")
                screen_text = scr.get("text") or ""
                if scr.get("ocr"):
                    sources.append({"text": scr["ocr"][:2000], "source": "screen-ocr"})
            except Exception:
                screen_text = ""
        block = sources_block(sources)
        system = SYSTEM_PROMPT
        if block or screen_text:
            user_prompt = (
                f"SOURCES:\n{block or '(none)'}\n\n"
                f"SCREEN (vision):\n{screen_text or '(not captured)'}\n\n"
                f"Boss: {user_text}\n\n"
                "Answer using ONLY the sources/screen above. Cite [S#] tags. "
                "If the answer is not in them, say you do not have a source for it."
            )
        else:
            user_prompt = user_text
        try:
            res = call_brain(user_prompt, system=system)
            raw = res.get("content") or ""
        except ProviderError as e:
            self.memory.audit("aurelius", "chat_failed", str(e)[:200])
            if sources:
                top = sources[0]
                return (f"Boss, my model paths are down right now ({str(e)[:140]}). "
                        f"From memory: {top['text']} (source: {top['source']})")
            return (f"Standing by, Boss — but every brain path failed: {str(e)[:220]}. "
                    "Fill a key in the Keys Hub, open the OpenCode desktop app, "
                    "or install `opencode` locally.")
        return compose_grounded_reply(raw, sources)

    # -- commands -------------------------------------------------------------
    def handle(self, text: str) -> str:
        t = (text or "").strip()
        low = t.lower()
        m = self.memory

        if low in ("", "exit", "quit"):
            return "Standing by, Boss."
        if low == "help":
            return HELP
        if low.startswith("remember:") or low.startswith("remember "):
            fact = t.split(":", 1)[1].strip() if ":" in t else t[9:].strip()
            rid = m.remember(fact, source="boss")
            return f"Stored, Boss. [{fact[:160]}]" if rid else "Already in memory, Boss."
        if low.startswith("memory about"):
            q = t[12:].strip()
            rows = m.recall(q, limit=15)
            if not rows:
                return "Nothing sourced on that yet, Boss. Teach me with `remember:` or `learn`."
            return "\n".join(f"• {r['text']} (source: {r['source']})" for r in rows)
        if low in ("what do you see", "what do you see?", "screen", "see screen"):
            scr = describe_screen()
            return scr["text"]
        if low.startswith("learn channel"):
            url = t[13:].strip()
            caps = load_settings().get("watch_caps") or {}
            res = learn_youtube_channel(m, url, cap=caps.get("youtube_per_run", 10))
            return (f"Watched channel, Boss: {res['videos_checked']} videos checked, "
                    f"{res['new_videos']} new, {res['facts']} facts stored with sources.")
        if low.startswith("learn "):
            url = t[6:].strip()
            res = learn_youtube_video(m, url)
            return (f"Learned, Boss. New: {res['new']}, facts stored: {res.get('facts', 0)}, "
                    f"transcript: {'yes' if res.get('transcript') else 'metadata only'}.")
        if low.startswith("ingest "):
            url = t[7:].strip()
            res = learn_instagram_post(m, url)
            return f"Ingested, Boss. New: {res['new']}, facts: {res.get('facts', 0)}."
        if low.startswith("watch youtube"):
            url = t[13:].strip()
            caps = load_settings().get("watch_caps") or {}
            wid = m.add_watcher("youtube", url, cap_per_run=caps.get("youtube_per_run", 10))
            ok_now, aid = m.request_action("watch_enable", f"watch youtube {url}", json.dumps({"watcher_id": wid}))
            return (f"Watcher #{wid} queued for YouTube channel. "
                    + ("Running under small-action policy." if ok_now else
                       f"Approval #{aid} needed before it runs — `approvals`, then `approve {aid}`."))
        if low.startswith("watch instagram"):
            target = t[15:].strip()
            caps = load_settings().get("watch_caps") or {}
            wid = m.add_watcher("instagram", target, cap_per_run=caps.get("instagram_per_run", 20))
            ok_now, aid = m.request_action("watch_enable", f"watch instagram {target}", json.dumps({"watcher_id": wid}))
            return (f"Watcher #{wid} queued for Instagram @{target}. "
                    + ("Running under small-action policy." if ok_now else
                       f"Approval #{aid} needed before it runs — `approvals`, then `approve {aid}`."))
        if low == "watchers":
            ws = m.list_watchers()
            if not ws:
                return "No watchers yet, Boss. `watch youtube <url>` or `watch instagram <handle>`."
            return "\n".join(
                f"#{w['id']} {w['platform']} {w['target']} cap={w['cap_per_run']} "
                f"{'APPROVED' if w['approved'] else 'awaiting approval'}" for w in ws)
        if low == "run watchers":
            due = [w for w in m.list_watchers() if w["approved"]]
            if not due:
                return "No approved watchers to run, Boss."
            out = []
            for w in due:
                try:
                    out.append(f"#{w['id']} {w['platform']}: {run_watcher(m, w)}")
                except Exception as e:  # noqa: BLE001
                    out.append(f"#{w['id']} error: {str(e)[:200]}")
            return "\n".join(out)
        if low == "approvals":
            rows = m.pending_approvals()
            if not rows:
                return "No approvals waiting, Boss. The empire is quiet."
            return "\n".join(
                "#{} [{}] {} - approve {}/deny {}".format(a["id"], a["kind"], a["detail"], a["id"], a["id"])
                for a in rows)
        if low.startswith("approve ") or low.startswith("deny "):
            parts = low.split()
            if len(parts) == 2 and parts[1].isdigit():
                aid = int(parts[1])
                ok = m.decide(aid, approve=(parts[0] == "approve"))
                if not ok:
                    return f"No pending approval #{aid}, Boss."
                if parts[0] == "approve":
                    return self._execute_approved(aid)
                return f"Denied #{aid}, Boss. Nothing executed."
            return "Usage: approve <id> / deny <id>"
        if low == "briefing":
            return build_briefing(m)
        if low.startswith("profit"):
            nums = [float(x) for x in re.findall(r"[\d.]+", t)]
            if len(nums) < 2:
                return "Usage: profit <cost> <price> [fees] [shipping]"
            while len(nums) < 4:
                nums.append(0.0)
            r = profit(nums[0], nums[1], nums[2], nums[3])
            return (f"Profit X-ray, Boss: cost {r['cost']}, price {r['price']}, "
                    f"fees {r['fees']}, shipping {r['shipping']} → margin {r['margin']} "
                    f"({r['margin_pct']}%), markup {r['markup_pct']}%, breakeven {r['breakeven_price']}.")
        if low == "store status":
            try:
                st = store_status()
                lines = [f"Store pulse, Boss: {st['open_orders']} open orders, {st['low_stock']} low-stock."]
                for o in st["orders"][:5]:
                    lines.append(f"• order #{o.get('id')} {o.get('total')} {o.get('currency')} ({o.get('status')})")
                return "\n".join(lines)
            except Exception as e:  # noqa: BLE001
                return f"Store not reachable, Boss: {str(e)[:300]}"
        if low.startswith("competitor "):
            url = t[11:].strip()
            r = competitor_price(url)
            m.remember(f"Competitor price {r['price']} for {r['title'] or url}",
                       source=url, topic="competitors")
            return f"Competitor price, Boss: {r['price']} — {r['title'] or url} (stored, sourced)."
        if low.startswith("scout "):
            q = t[6:].strip()
            rows = scout(q)
            if not rows:
                return "Scout came back empty, Boss."
            return "\n".join(f"• {r['title']} — {r['url']}" for r in rows)
        if low.startswith("draft listing"):
            rest = t[13:].strip()
            title, price = rest, None
            if "|" in rest:
                title, ptxt = [s.strip() for s in rest.split("|", 1)]
                try:
                    price = float(re.sub(r"[^\d.]", "", ptxt) or 0) or None
                except ValueError:
                    price = None
            facts = [r["text"] for r in m.recall(title, limit=8)]
            payload = make_listing(title, facts, price)
            ok_now, aid = m.request_action(
                "publish_product", f"draft listing: {title} @ {price}",
                json.dumps(payload))
            return (f"Draft forged, Boss (grounded in {len(facts)} sourced facts): {title}. "
                    + ("Small-action policy: draft only, nothing published." if ok_now else
                       f"Approval #{aid} required to push to store — `approve {aid}`."))
        if low == "keys status":
            return status_lines()
        if low == "keys test":
            ok, report = test_keys()
            return ("Keys Hub test, Boss:\n" + report + ("\nAll filled keys OK." if ok else ""))
        if low.startswith("keys set "):
            parts = t.split()
            if len(parts) >= 4:
                from .config import set_key
                try:
                    set_key(parts[2], parts[3])
                    return f"Key stored for {parts[2]}, Boss. It stays in config/keys.json (git-ignored)."
                except ValueError as e:
                    return str(e)
            return "Usage: keys set <provider> <key>"
        if low == "instagram login":
            from .browser_profile import open_login
            ok = open_login()
            return ("Instagram browser session saved, Boss. Approved watchers "
                    "will now learn from accounts you follow."
                    if ok else "No Instagram session yet, Boss — see the message above "
                                "(needs an interactive console + pip install playwright).")
        if low == "instagram status":
            from .browser_profile import has_session
            from .meta_api import status as meta_status
            ms = meta_status()
            lines = [f"Browser profile: {'logged in' if has_session() else 'not logged in'} "
                     "(watching other accounts)"]
            if ms["configured"]:
                lines.append(f"Meta API (your account): connected, IG id {ms['ig_user_id']}")
            else:
                lines.append(f"Meta API (your account): not configured "
                             f"(token {'filled' if ms['has_token'] else 'missing'}, "
                             f"ig_user_id {ms['ig_user_id']}) — `instagram connect` for steps")
            return "\n".join(lines)
        if low == "instagram connect":
            from .meta_api import CONNECT_STEPS
            return CONNECT_STEPS
        if low == "instagram media":
            from .meta_api import configured as meta_configured
            from .meta_api import list_media
            if not meta_configured():
                return ("Your Instagram business account isn't connected yet, Boss. "
                        "`instagram connect` lists the steps (token + ig_user_id).")
            try:
                items = list_media(limit=5)
                if not items:
                    return "No media found on your connected account, Boss."
                return "\n".join(f"• {i['media_type']} {i['timestamp'][:10]} "
                                 f"{i['caption'][:80]} — {i['permalink']}" for i in items)
            except Exception as e:  # noqa: BLE001
                return f"Meta API error, Boss: {str(e)[:250]}"
        if low.startswith("instagram post "):
            from .meta_api import configured as meta_configured
            if not meta_configured():
                return ("Can't post yet, Boss — your own IG account isn't connected. "
                        "`instagram connect` for the steps.")
            rest = t[len("instagram post "):].strip()
            if "|" not in rest:
                return "Usage: instagram post <image-or-video-url> | <caption>"
            url, caption = [s.strip() for s in rest.split("|", 1)]
            payload = ({"video_url": url, "caption": caption}
                       if url.lower().split("?")[0].endswith((".mp4", ".mov"))
                       else {"image_url": url, "caption": caption})
            ok_now, aid = m.request_action(
                "post_social", f"post to Instagram: {url} — {caption[:80]}",
                json.dumps(payload))
            return ("Post queued, Boss." if ok_now else
                    f"Approval #{aid} required before posting — "
                    f"`approvals`, then `approve {aid}`.")
        if low == "autostart status":
            from .autostart import status as autostart_status
            st = autostart_status()
            return (f"Autostart: {'ON' if st['registered'] else 'OFF'} "
                    f"(platform {st['platform']}, {st['path']}). "
                    "`autostart on` starts AURELIUS at next login.")
        if low == "autostart on":
            from .autostart import set_autostart
            ok, msg = set_autostart(True)
            return msg if ok else f"Could not enable autostart, Boss: {msg}"
        if low == "autostart off":
            from .autostart import set_autostart
            _, msg = set_autostart(False)
            return msg
        if low.startswith("ask "):
            return self.chat(t[4:].strip())
        if low == "voice on":
            self.voice_on = True
            return "Voice on, Boss. I will speak replies in this session."
        if low == "voice off":
            self.voice_on = False
            return "Voice off, Boss."
        if low == "voice list":
            from .voice import voice_collection_report
            return voice_collection_report()
        if low.startswith("voice set "):
            from .voice import set_default_profile
            name = t[10:].strip().lower()
            if set_default_profile(name):
                self.voice_profile = name
                return f"Voice profile set, Boss: {name}."
            return f"Unknown profile {name!r}. `voice list` shows the collection."
        if low == "voice setup":
            from .voice_setup import run_setup
            chosen = run_setup()
            self.voice_profile = chosen
            return f"Voice setup complete, Boss: {chosen}."
        if low == "voice test":
            from .voice import SAMPLE_LINE, speak as voice_speak
            res = voice_speak(SAMPLE_LINE, self.voice_profile)
            if res.get("ok"):
                return (f"Voice check, Boss ({res['profile']} via {res['engine']}): "
                        f"{res['seconds']}s warped audio played.")
            return "Voice check failed, Boss — no free engine available (SAPI on Windows / edge-tts+ffmpeg / piper)."
        if low.startswith("voice say "):
            from .voice import speak as voice_speak
            line = t[10:].strip()
            res = voice_speak(line, self.voice_profile)
            return (f"Spoken, Boss ({res.get('engine')})." if res.get("ok")
                    else "I could not speak that, Boss — no free engine available.")
        # default: grounded chat (screen only when Boss asks to see)
        return self.chat(t, use_screen=("see" in low or "screen" in low))

    def _execute_approved(self, approval_id: int) -> str:
        rows = self.memory.pending_approvals()
        # approval was just decided; read its record via audit-independent query
        import sqlite3
        conn = sqlite3.connect(str(self.memory.db_path))
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
        conn.close()
        if not row:
            return f"Approved #{approval_id}, Boss."
        kind, payload = row["kind"], row["payload"] or "{}"
        try:
            data = json.loads(payload)
        except ValueError:
            data = {}
        if kind == "watch_enable" and data.get("watcher_id"):
            self.memory.approve_watcher(int(data["watcher_id"]))
            return f"Approved and enabled — watcher #{data['watcher_id']} will run on schedule, Boss."
        if kind == "post_social":
            from .meta_api import publish_media
            try:
                posted = publish_media(image_url=data.get("image_url"),
                                       video_url=data.get("video_url"),
                                       caption=data.get("caption", ""))
                return (f"Posted to your Instagram, Boss: "
                        f"{posted.get('permalink') or posted.get('id')}")
            except Exception as e:  # noqa: BLE001
                return f"Approved, but the post failed: {str(e)[:300]}"
        if kind == "publish_product":
            from .ecommerce import push_draft_listing
            try:
                created = push_draft_listing(data)
                return f"Draft pushed to store, Boss: product #{created.get('id')} ({created.get('status')})."
            except Exception as e:  # noqa: BLE001
                return f"Approved, but the store push failed: {str(e)[:300]}"
        return f"Approved #{approval_id} ({kind}), Boss. Executed under your authority."
