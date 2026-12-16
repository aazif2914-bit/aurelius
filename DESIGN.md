# Zeno interface

Companion puts Talk, typing, the latest reply, reminders, and conversation
history in one place. The presence changes with microphone activity, reply
generation, and playback. The audio animation uses amplitude and service state.
Conversation search in Memory shows what the user said alongside sourced facts.

The Windows companion opens maximized by default. Wide screens place the
clock, current state, reply and controls beside the particle sphere. Narrow
screens stack them. The sphere responds to pointer movement, taps and audio
levels. Reduced motion stops the continuous animation. The menu and System
overview open as drawers, keeping the main stage available for conversation.

Talk and the manual listening hotkey can interrupt active playback. Zeno
waits up to 800 ms for playback to release before the normal capture checks.
Muting cancels a pending interruption. Hands-free capture during playback requires a separate opt-in and a playback reference. The local echo filter removes a delayed, scaled copy of outgoing speech. Reverberation and multiple speakers can still confuse it.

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
