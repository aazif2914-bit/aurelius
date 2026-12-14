# Zeno interface

Companion puts Talk, typing, the latest reply, reminders, and conversation
history in one place. The presence changes with microphone activity, reply
generation, and playback. The audio animation uses amplitude and service state.
Conversation search in Memory shows what the user said alongside sourced facts.

The original web interface uses a blue and violet palette, an animated Canvas
core, and local Newsreader, DM Sans, and IBM Plex Mono fonts. The sidebar
offers direct navigation and a one-shot Talk button. The context rail shows
connection, approval, and system status. On smaller displays the rail closes
and navigation moves behind a menu. Reduced-motion preferences stop the
continuous core animation.

Settings and secondary actions have addressable views. Workflows offers a
preview and shows each command’s outcome. Approvals lists consequential
actions before they execute. Tools lists examples, prerequisites, and expected
outputs. The command palette is available with Ctrl+K or Cmd+K.

The Windows desktop app hosts the same interface in a native WebView2 window.
The browser dashboard remains available from the CLI. The frontend is served
locally and has no build step or CDN dependency.

Run the Python suite with `python -m unittest discover -s tests`. Run
`python scripts/check_dashboard.py` with Playwright and a locally installed
Chromium browser for responsive and interaction checks. The browser check
uses a temporary workspace. See [feature verification](docs/USAGE.md#verifying-features)
for checks that need an account, permission, or device.
