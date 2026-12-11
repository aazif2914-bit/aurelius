<p align="center"><img src="assets/logo.png" alt="AURELIUS emblem" width="180"></p>

# AURELIUS

![tests](https://github.com/aazif2914-bit/aurelius/actions/workflows/tests.yml/badge.svg) ![license](https://img.shields.io/badge/license-MIT-blue)

<p align="center"><img src="assets/demo.gif" alt="AURELIUS War Room dashboard tour" width="860"></p>

A lightweight, local-first personal AI agent — your chief of staff for your
workstation and your business. Original codebase, written from scratch
(see `PROVENANCE.md`). Runs comfortably on a 2-core / 8 GB laptop.

One-line launch (deps auto-install on first run; first setup also
auto-installs the OpenCode CLI + voice of your choice):

```powershell
.\run.ps1            # Windows
./run.sh             # macOS / Linux
# or: python aurelius.py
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
  OpenAI-compatible endpoint (`keys status`, dashboard, or `config/keys.json`).
- **Screen awareness** — sees your screen on request (vision via your models,
  OCR fallback locally) and only reports what is actually visible.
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
  HUD War Room dashboard, and dev utilities (git/code summary/OpenCode
  delegation, game/flight/bounty watchers).

No Claude/Gemini API subscription? No problem: the OpenCode paths work
keyless, and a free Google AI Studio key pasted into the Keys Hub unlocks
Gemini vision. Your consumer subscriptions are never scraped.

## Quick start

```text
hi                                   # chat as Boss
what do you see?                     # screen awareness (grounded)
remember: supplier is Acme GmbH      # sourced memory
learn youtube <channel-or-video-url> # ingest + extract facts
watch youtube <channel-url>          # approval-gated account watcher
watch instagram <handle>             # approval-gated, capped
approvals                            # review important actions
briefing                             # company morning briefing
profit 40 99 12                      # cost, price, fees -> margin math
store status                         # WooCommerce pulse
keys status                          # Keys Hub
dashboard                            # local web panel (keys, approvals, briefing)
voice test                           # hear the warped commander voice
voice on                             # speak replies (REPL)
voice list / voice set <profile>     # aurelius_prime / _cold / _brief / _natural
autostart on|off|status              # start AURELIUS automatically at login
```

## Voice (free, no cloning) — best sound, your pick at setup

First launch runs a **voice picker**: it plays a 3-second sample of each
candidate, you pick by number, and only the chosen engine auto-installs
(pip wheels + at most one upstream Piper model download; failure → built-in
Windows voice, setup never breaks). Reopen anytime with `voice setup` or
the dashboard Voice dropdown (with ▶ preview).

- `aurelius_villain` (default) — Edge neural `en-GB-RyanNeural` + villain warp v2: pitch 0.78 (floored, never cartoonish), sub-octave weight, subtle comb resonance, peak-only saturation. The deep, calm commander.
- `aurelius_offline` — Piper deep male (`en_GB-alan-medium`, downloaded once) + warp. Works fully offline.
- `aurelius_villain_sapi` — built-in Windows voice + warp. Zero install.
- `aurelius_natural` — same neural voice, clean/unwarped.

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
