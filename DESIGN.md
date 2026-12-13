# Zeno operations console

## Intent and ownership

Zeno is a personal assistant with a practical operations interface. Asking it to
work is the main action. Configuration and review live in distinct addressable
views. The web implementation owns this document, `zeno/ui/`, and dashboard
delivery. Preserve Brain commands and approval execution.

## Visual references

Reviewed December 12, 2026, including the actual screen artwork:

- [Territory Studio: Marvel’s Avengers, Age of Ultron](https://territorystudio.com/project/marvels-avengers-age-of-ultron/)
  — Stark’s engineering panels, dark architecture, amber wireframe assemblies,
  and restrained cyan diagnostics.
- JARVIS / Iron Man interface image references found through Google Images
  — technical typography, a central object study, and a clear display hierarchy.
- https://linear.app/features — persistent workspace navigation and separators.
- https://www.raycast.com/core-features/ai — command-first interaction and
  useful starting actions next to the composer.

No film frame, screenshot, logo, character, or third-party UI source is shipped.
The static Zeno core illustration is original and reproducible using
`python scripts/make_core.py`. It is explicitly labeled a concept render,
not a live sensor or a visualization of AI activity.

## Direction and tokens

An engineering console: deep navy surfaces, amber linework, cool steel text,
precise rules and a disciplined layout. Chakra Petch display type; DM Sans for
reading and controls; IBM Plex Mono for short technical labels. Fonts are local
and distributed with their SIL OFL notices.

| Token | Value | Use |
| --- | --- | --- |
| Background | `#090e13` | Main work area |
| Surface | `#0e1720` | Composer and settings |
| Text | `#e2e9ee` | Body text |
| Muted | `#8e9fae` | Secondary text |
| Rule | `#24313c` | Structural separators |
| Navigation | `#0b1118` | Sidebar |
| Amber | `#daa267` | Main action and identity |
| Cyan steel | `#88b8c2` | Secondary illustration and status |

Desktop sidebar: 216px. Context rail: 256px, hidden below 1180px. At 760px,
navigation becomes an explicit expandable menu. Content stays readable at
small laptop widths. Controls are at least 44px; coarse pointer targets grow
to 48px. Small technical captions are decorative; critical state and control
labels use readable body sizes.

## Behavior and performance

- Default launch is the desktop shell (`zeno/desktop.py`): one native ZENO
  window via pywebview/WebView2 over an internal ephemeral localhost port,
  with the scheduler thread inside the app. No separate browser tab or
  user-facing URL. `--browser`, the `dashboard` command, and automatic
  fallback when the desktop runtime is missing keep the browser form.
- Objectives run as background jobs (max two concurrent) with per-task rows
  in SQLite; the Army view polls while open and shows live progress.
  An autonomy policy (`autonomy` in config: publish/send/build/deploy/
  trade = auto|approval) decides whether side-effecting steps execute via
  the approval executor immediately or wait in the queue. Mutating API
  calls require the per-launch page token.
- Shell follows the reference structure (top taskbar with state badge and
  waveform, collapsible sidebars, center page stack, Settings Hub) in
  original Zeno styling: left nav 216px expandable to icon rail, right
  context rail collapsible, Ctrl+K opens a command palette, and the
  command-bar border reflects real state (online/listening/thinking/
  attention). Devices page aggregates smart-home/phone/Spotify/broker/
  Discord status; Connections adds per-service test cards; Voice Studio
  gains companion switches and input/output device selectors persisted to
  config; Settings Hub includes a Brain model card fed by the running
  OpenCode desktop app (`provider/model`), with Save and Test.
- Depth features are original implementations behind the same command and
  approval paths: streaming-conversation segments reuse the wake VAD;
  forged skills run sandboxed in subprocesses and are matched into plans
  by description overlap; the heal sentry only *records* exceptions;
  generated circuit SVGs and Office/PDF outputs land in `data/`.
- Agent Army view: six department panels (Trading Desk, Content Studio,
  Business Ops, Software Dev, Research & Intel, Growth Engine) plus a
  Central Intelligence staff row (Memory, Critic, Evolver, Guardian).
  Status comes from real audit rows (`/api/agents`); idle agents say so.
  Trader figures are paper-simulation only and labelled as such.
- URL fragments identify each view; back/forward and direct links work.
- Enter runs a directive; Shift+Enter adds a line. Ctrl/Cmd+K opens the
  command palette. The home surface is a center core stage with chat bubbles
  and expandable execution-trace cards above a sticky command bar; system
  gauges and recent objectives sit in the left wing, services and approvals
  in the right wing.
- Microphone input is explicit and visible. **Companion mode is on by
  default**: the app starts background ears at launch, streams the system
  microphone continuously with RMS voice-activity segmentation (sounddevice)
  plus a short pre-roll, and transcribes offline with faster-whisper
  (`base.en` beam-5, cached model; Vosk/SAPI fallback). “Hey Zeno” — including
  common mishears — opens a 12-second hands-free window; directives run
  through the Brain and replies are spoken with the selected voice. Voice
  Studio exposes always-listening / spoken-replies switches, the follow-up
  window, live mic level, engine and last heard/reply. Push-to-talk remains
  one-shot (browser speech or `/api/listen`), and an optional Ctrl+Space
  hotkey is available when pynput is installed. The offline ASR path is
  local; no audio is uploaded by default.
- Async work shows pending state immediately and prevents duplicate submits.
- Errors remain close to the action. Failed requests never report success.
- Fetched/user text uses DOM text nodes. Actions carry data via closures.
- Empty states suggest a useful next step without invented activity.
- Source deletion requires explicit confirmation. Approvals execute via Brain.
- No WebGL, animation loop, CDN script, or frontend build runtime. The static
  SVG is an intentional performance choice for a 2-core / 8 GB machine.
- CSS feedback uses 120–160ms. Reduced-motion disables transitions.
- System metrics use a fast endpoint that skips the Windows battery probe and
  external store requests. Poll local status every 30 seconds while visible.

## Validation

Run the Python suite and `python scripts/check_dashboard.py`. The latter uses
a temporary database and the real HTTP handler, checks all views at desktop,
laptop, tablet and phone sizes, submits commands, exercises real approval
execution for a local watcher, checks source text escaping, API failures,
keyboard input, local assets and reduced-motion. It records screenshots and
results in `data/ui-check/`. Credential writes, startup registration and voice
synthesis are mocked or replaced with a fake speech device for the interaction
checks. Live external providers, a real microphone and
actual voice quality need configured accounts/engines to validate separately.
