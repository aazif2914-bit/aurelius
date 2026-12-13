<p align="center"><img src="assets/mark.svg" alt="ZENO emblem" width="72"></p>

# ZENO

![tests](https://github.com/aazif2914/zeno/actions/workflows/tests.yml/badge.svg) ![license](https://img.shields.io/badge/license-MIT-blue)

<p align="center"><img src="assets/workspace.png" alt="Zeno operations console with amber geometric core, command composer, and workspace status" width="1100"></p>

A lightweight, local-first personal AI agent — your chief of staff for your
workstation and your business. Original codebase, written from scratch
(see `PROVENANCE.md`). Runs comfortably on a 2-core / 8 GB laptop.

One-line launch (deps auto-install on first run; first setup also
auto-installs the OpenCode CLI + voice of your choice):

```powershell
.\run.ps1            # Windows
./run.sh             # macOS / Linux
# or: python zeno.py
```

**📖 Complete instructions — what it can do and how to use it properly:
[`docs/USAGE.md`](docs/USAGE.md)** (first setup, commands, memory &
grounding, Keys Hub, screen awareness, account learning, approvals,
company mode, autostart, troubleshooting).

## What it does

- **Boss-first persona** — a composed personal agent, J.A.R.V.I.S.-style in
  role (never impersonating any actor/character): "Standing by, Boss."
- **Every brain door** — OpenCode desktop-app service, local `opencode serve`,
  and direct APIs, automatically ordered with a free-model ladder.
- **Fillable API Keys Hub** — paste keys for Claude, Gemini, OpenAI, Groq,
  DeepSeek, OpenRouter, NVIDIA, OpenCode Console, or any custom
  OpenAI-compatible endpoint: in Connections → Custom endpoint, paste your
  base URL (`https://api.example.com/v1`) and model name, then **Save
  endpoint** and **Test saved keys** to connect (`keys status`,
  dashboard, or `config/keys.json`).
- **Screen awareness** — background screen watch keeps a fresh “what am I
  doing” context (local OCR / vision on window change); ask `what do you
  see?` or hit **Look now** for a full vision read of your screen (vision
  via your models, OCR fallback locally) that only reports what is
  actually visible. Voice commands like “open YouTube search cats” execute
  instantly in your browser, and “watch and build \<YouTube link\>” learns a
  video, reads its design from sampled frames, and builds an original
  website in that style, opening the preview when ready. “Watch and learn
  \<link\>” goes deeper: native video understanding when the model
  supports it (frames+captions fallback), saving timestamped notes you can
  ask about later.
- **Grounded answers** — factual replies cite memory/screen/tool sources or
  abstain ("I don't have a source for that, Boss"). Numbers are checked
  against sources before speaking.
- **Memory that grows** — facts and knowledge items in local SQLite, each
  tagged with its source URL/file and timestamp.
- **Learns by watching accounts** — YouTube channels/playlists are ingested
  automatically (transcripts → sourced facts). Instagram: drop-in post
  links, a user-logged-in browser profile for whole-account watching, and
  the official Meta API for your own business account — all approval-gated
  and capped. See `docs/USAGE.md` §6.
- **Automations + approvals** — schedulers, watchers and routines run on
  their own for small reversible decisions; anything important (publish,
  price change, send, pay, delete) waits in an approvals queue for your tap.
- **Company mode** — WooCommerce store pulse (orders, low stock), profit
  math, competitor price watch, product scouting, grounded listing drafts,
  and a morning briefing. Publishing always needs approval.
- **Full workstation agent** — apps/files/clipboard/system control,
  reminders, weather, media keys, cleanup-to-trash (Phases A–J in
  `docs/USAGE.md` §11): offline ears + wake word, approval-gated desktop/
  browser hands and macros, Android bridge + official messaging channels,
  gesture/background watching, memory graph + proactive suggestions,
  complete commerce suite (site forge, promo reels, paper-trading
  simulator), own-network guard + PIN vault, IoT/drone planners,
  operations dashboard, and dev utilities (git/code summary/OpenCode
  delegation, game/flight/bounty watchers).

No Claude/Gemini API subscription? No problem: the OpenCode paths work
keyless, and a free Google AI Studio key pasted into the Keys Hub unlocks
Gemini vision. Your consumer subscriptions are never scraped.

## Operations workspace

The dashboard takes visual cues from the engineering screens in JARVIS and
*Age of Ultron*: dark structural panels, amber wireframe detail, technical
type, and cool status accents. The original static core artwork keeps GPU use
low. It is labeled a concept render; the adjacent status indicators show real
workspace data. References and design tokens live in [`DESIGN.md`](DESIGN.md).

The sidebar separates Operations, Approvals, Memory, Automations, Agent Army,
Connections, Voice Studio, and Privacy & Activity. The Agent Army view shows
the six departments with real per-agent status and an autonomy policy panel
(publish/send/build/deploy/trade: Auto runs when the account is connected,
Approval queues for your tap). Press **Ctrl+K** (Mac: **⌘K**) to focus
the command bar. **Enter** runs a directive; **Shift+Enter** adds a line. Views
and memory searches have direct URLs. Fonts and artwork load locally.

Talk to it: **companion mode is on by default**. The desktop app opens the
system microphone at launch and streams it continuously through offline
speech-to-text; say **“Hey Zeno”** followed by a directive, and Zeno answers
aloud. After the wake word a 12-second hands-free window stays open, so you
can keep talking without repeating it. The command bar has exactly two buttons:
the **microphone toggle** (ON = always listening, Zeno replies out loud;
OFF = silent, just type) and **Send**. Voice Studio has the two companion switches
(always listening / spoken replies), a follow-up-window control, live mic
level and the last heard phrase. While listening, the status line under the
command bar shows live feedback — *Listening… I can hear you*, the awake
state after “Hey Zeno”, and the last heard words — so you always know Zeno
heard you. Zeno greets you aloud on launch and speaks conversationally
(asks a short follow-up when it helps); spoken replies are cleaned of
markdown, bullets and URLs so symbols are never read aloud. The background
service is independent of the browser speech engine and keeps running while
Zeno is open.

For the offline ears install the small companion pack once:

```powershell
pip install -r requirements-companion.txt
```

It pulls `faster-whisper` and downloads the `base.en` model (~140 MB) on first
use. Without it, companion mode falls back to the Windows SAPI recognizer,
and the Voice Studio system-mic test remains available. The system-wide **Ctrl+Space** hotkey can
also be enabled from Voice Studio.

**Brain model:** Settings Hub → **Brain model** lists the models exposed by
your running OpenCode desktop app (`provider/model`), saves the choice on this
machine, and includes a **Test model** button. The choice applies to chat,
voice and Agent Army runs. Terminal equivalents: `model`, `model set
<provider/model>`, `companion on|off|status`.

Double-click **`Zeno.bat`** (Windows) to open the Zeno desktop app window —
one native window, no separate Chrome tab and no URL to manage; the scheduler
runs inside it. From a terminal: `python main.py` (or `python main.py app`)
opens the same app, `python main.py app --browser` / `python main.py dashboard`
uses the browser instead, `python main.py chat` is the terminal REPL, and
`python main.py service` runs headless (dashboard server + scheduler).

## Quick start

```text
hi                                   # chat as Boss
what do you see?                     # screen awareness (grounded)
remember: supplier is Acme GmbH      # sourced memory
learn youtube <channel-or-video-url> # ingest + extract facts
watch youtube <channel-url>          # approval-gated account watcher
watch instagram <handle>             # approval-gated, capped
approvals                            # review important actions
objective <goal>                     # Agent Army background job: plan -> assign -> execute -> review
objective now <goal>                 # same, synchronously with the full report
objective status [id] / objectives   # background job progress and history
plan <goal>                          # dry-run plan for an objective
agents                               # the 12 agents in 6 departments, with real run status
autonomy                             # full-autonomy policy (auto|approval per action)
quote <sym> / backtest <sym>         # live market data + simulation backtest
trade buy|sell <sym> <qty>           # broker order when configured, else paper fallback
leads / lead add / ad insights       # CRM pipeline + real Meta Ads insights
deploy staging                       # push HEAD to the staging branch
circuit <components>                 # pinouts + starter Arduino sketch
forge skill <name> | <purpose>       # Crucible: generate -> sandbox-test -> register a skill
skills / skill run <name> | <query>  # list/run forged skills
self heal / heal status              # failure analysis + repair dev tasks
converse [turns]                     # hands-free voice conversation loop (terminal)
office doc|sheet|slides|pdf …        # Word/Excel/PowerPoint/PDF generation
spotify search|play <query>          # Spotify catalog + playback (needs token)
home list|on|off                     # Home Assistant devices
route <from> to <to>                 # geocoded route distance
calendar add <title> | <when>        # local calendar events
clipboard sentry                     # analyse clipboard (flags secrets)
freeze/thaw, brightness, wifi, theme # deeper Windows controls
mcp servers|tools|call               # MCP stdio servers from config
discord on                           # Discord bot via the Brain (optional dep)
update check                         # latest GitHub commit check
vision watch / anticipate / gesture check
converse stream                      # continuous streaming voice conversation
mail inbox / image <prompt> / dm list / shop <q> | <max> / reverse <path>
home tuya list|on|off                # Tuya LAN devices (optional tinytuya)
office merge-pdf / pdf-text          # PDF merge + text extraction
undo                                 # restore the last trashed file
briefing                             # company morning briefing
profit 40 99 12                      # cost, price, fees -> margin math
store status                         # WooCommerce pulse
keys status                          # Keys Hub
dashboard                            # local operations workspace
listen                               # push-to-talk via the system microphone
wake                                 # listen for the Zeno wake word
companion on|off|status              # always-listening ears + spoken replies
model / model set <provider/model>   # OpenCode desktop brain model
hotkey                               # global Ctrl+Space push-to-talk (pynput)
voice test                           # hear the warped commander voice
voice on                             # speak replies (REPL)
voice list / voice set <profile>     # zeno_prime / _cold / _brief / _natural
autostart on|off|status              # start ZENO automatically at login
```

## Voice (free, no cloning) — best sound, your pick at setup

First launch runs a **voice picker**: it plays a 3-second sample of each
candidate, you pick by number, and only the chosen engine auto-installs
(pip wheels + at most one upstream Piper model download; failure → built-in
Windows voice, setup never breaks). Reopen anytime with `voice setup` or
the dashboard Voice Studio (with a Preview button for every profile).

- `zeno_villain` (default) — Edge neural `en-GB-RyanNeural` + villain warp v2: pitch 0.78 (floored, never cartoonish), sub-octave weight, subtle comb resonance, peak-only saturation. The deep, calm commander.
- `zeno_offline` — Piper deep male (`en_GB-alan-medium`, downloaded once) + warp. Works fully offline.
- `zeno_villain_sapi` — built-in Windows voice + warp. Zero install.
- `zeno_natural` — same neural voice, clean/unwarped.

Engines are free (Edge neural / Piper / SAPI / espeak-ng) with automatic
fallback. No voice cloning and no actor samples are used or shipped;
profiles live in `config/voices.json` (see `voices.example.json`), Piper
models download from upstream at setup and are not redistributed here.
Test samples: `data/voice_*.wav`.

## Tests

```powershell
python -m unittest discover -s tests
```

## License

MIT — see `LICENSE`. Provenance & third-party notes: `PROVENANCE.md`.
