# Zeno feature repair audit

| Entry point | Prerequisites | Expected result and reproducible check |
| --- | --- | --- |
| Companion, Voice Studio and Ctrl+Space | Windows speech input or an offline ASR and compatible input; pynput for the global hotkey | Talk and the hotkey open a manual turn; Voice Studio only previews a transcript. Switch Mic off during capture and retry after a restart. See `test_dashboard` and `test_wake_stream`. |
| Settings | Windows user Startup folder writable | The switch tracks the presence of the per-user launcher. Enable and disable in a temporary Startup folder with `test_setup_autostart`; the off request must return success even when already off. |
| System overview | Running desktop dashboard | Scroll until This machine is visible while the header stays fixed. Read system status with disk access denied: memory and other metrics still return. |
| Devices and Connections | Hardware, account or dependencies listed in the selected card | Open the setup link from a card or System overview. Test connection returns a shared status and no credentials. `test_dashboard` checks the HTTP paths and `test_depth` covers Tuya error responses. |
| Conversation and Memory | Local database; configured API or OpenCode for general model answers | Send a text or voice turn, open its conversation again, and search memory. `test_conversation` checks thread history and secret redaction. |
| Actions and Automations | Running scheduler; service prerequisites for external watchers | Schedule two different local times, reopen the state and acknowledge a due reminder. Run the limited Android watcher fixture in `test_feature_contracts`. |
| Workflows and Approvals | Local database and an approval policy | Inject a failed approved action. The workflow records failure and repeat approval does not rerun the action. See `test_feature_contracts`. |
| Screen and workstation | Readable screen or folder; separate opt-ins for background screen capture and cloud processing | Confirm screen watch and cloud analysis are gated; run the workstation and screen tests. Clipboard, display, and desktop controls may need an interactive Windows session. |
| Tools, website, and slideshow | Topic or title; FFmpeg for MP4 | Start concurrent fixture jobs and check for separate IDs and outputs; a slides-only build must say so. See `test_feature_contracts` and `test_video_build`. |
| Video notes | Video URL and an available caption or video source | Test caption fallback and retry a metadata-only entry. See `test_feature_contracts` and `test_video_build`. |
| Commerce | WooCommerce credentials for data; dashboard fixtures for failure | A failed connection does not imply a clear store. Check with `test_feature_contracts`. |
| Model routing | Configured API key for ordinary chat or available OpenCode | In fixtures, route coding and keyless requests to OpenCode; fall back on rate limit without retrying the paid API. |
| Desktop launch | Local desktop runtime | `test_desktop` verifies native window routing and browser fallback. The current Zeno source has no tray actions. The Settings switch affects the next sign-in. |

## Brahma Evo references

The local tree was inventoried. Voice capture and playback coordination were compared with the entry point and sound manager, audio-device handling with the core audio module, and setup organization with the dashboard and smart home surfaces. Zeno keeps a separate hard mic switch because Brahma's mute path can continue listening for a wake phrase.

## Live integration checks

No service credentials were configured in the build workspace. Android platform-tools were unavailable. Account, LAN, and phone checks therefore need setup; automated fixtures exercise representative outcomes.
