# Brahma AI feature comparison

Compared with the local `Brahma-AI-main` Electron edition. Zeno's existing voice
pipeline is outside this update.

| Brahma surface | Zeno equivalent or current scope |
|---|---|
| Mini dock | **Open compact dock** creates an always-on-top native window and continues the selected conversation. Browser sessions have a compact view. |
| Project folder picker and editor workspace | **Workspace → Projects** creates or links real folders, lists their contents, opens Explorer and prepares local Git and code checks. Project files are not added to model context automatically. |
| Saved sequences and schedule | **Workspace → Sequences** has editable sequences, portable JSON packs, and daily approval requests. Each approval holds a reviewed snapshot. Failed steps stop the run and record partial completion. |
| Active window and visual overlays | **Workspace → Desktop** provides explicit active-window and screen previews. The new native status overlay stays above other windows. It shows Zeno status instead of drawing a border around another app. |
| Clipboard history | **Workspace → Clipboard** saves and reuses text on demand and rejects recognizable credentials. It does not monitor other copies. |
| App aliases and suggestions | **Workspace → Desktop** saves aliases usable through `open app <alias>`. Workspace shows pending approvals and due reminders. App usage prediction is not implemented. |
| Appearance and startup | **Settings** has saved palettes and the existing startup switch. |
| Browser automation | Zeno already has search, page reading and approval-gated Playwright steps. The workspace links to them. A failed step now ends the run with a partial result if something completed. |
| Desktop actions, gestures and file tools | Existing file search, read, trash approvals, macros, and screen and motion checks are available in Zeno. The native Windows cursor can follow a bright green marker after the user arms it; gesture clicking and camera recognition without a marker are not implemented. |
| Smart home | Zeno adds explicit TP-Link Kasa/Tapo connection checks and switches with approval, alongside its existing Home Assistant and Tuya paths. Direct TP-Link needs the optional Python dependency and a supported LAN device. |
| Phone and mobile link | Zeno already pairs a browser companion with a revocable LAN QR session. The native Android companion uses the same pairing link for text chat. It does not expose desktop commands. |
| Plugins | Workspace imports declarative sequence packs with a fixed set of operations. Zeno also lists configured MCP integrations. Zeno can run a registered trusted Python script in a separate process after approval, with a file hash check. |
| Developer tools, messaging, travel, calendar, YouTube and reminders | Existing Zeno routes provide project summaries, approved development tasks and messaging, flight search links, calendar, video learning and reminders. Provider/device-specific features depend on the corresponding connection. |
| Firebase accounts and Electron setup | Zeno has an optional encrypted snapshot flow through a user-selected cloud folder and a per-user Windows installer. A Firebase account is not required. |

## Direct TP-Link setup

In a source installation, install `python-kasa` from the optional requirements
and enter the device's local IPv4 address under **Devices → TP-Link Kasa & Tapo**.
For devices that require authentication, set `ZENO_KASA_USERNAME` and
`ZENO_KASA_PASSWORD` for the Zeno process, or set the `kasa.username` and
`kasa.password` fields in local config. The portable Windows package can use
Home Assistant for TP-Link devices.
