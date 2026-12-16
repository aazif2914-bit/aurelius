# Zeno feature audit

In the 0.5.3 live Voice Studio diagnostic on the Realtek microphone, the user
enrolled with 4.6 seconds of clear speech. Two subsequent spoken wake trials
recognized the phrase and matched the speaker. An ordinary-speech trial
matched the speaker and did not trigger wake. Test samples stayed in memory.

The Windows checks use the packaged dashboard on the development laptop. Local
test cases use temporary databases, controlled audio and service fixtures.

| Area | Entry point and prerequisite | Observable result and check |
| --- | --- | --- |
| Voice | Voice Studio → Test Hey Zeno. Enable the microphone and select the Realtek input. | The Realtek WASAPI listener opened. Laptop speaker playback and the live listening window produced no confirmed wake. The offline detector accepted two recorded wake phrases and rejected three speech clips. Launching the phrase test with Mic off returned the input-disabled message. |
| Speaker matching | Voice Studio → Enroll my voice and Test voice match. Install the CAMPPlus model first. | Synthetic same-speaker and different-speaker tests exercised the filter locally. The live diagnostic also matched the enrolled user. A second live speaker was unavailable. |
| Conversation and memory | Use Conversation or Talk. Save a fact with `remember:` and correct it in Memory → Manage fact. | The reopen test preserves the conversation and facts. The correction survives reopening and the removed fact disappears from saved memory. Prior conversation exchanges remain independently searchable. |
| Reminders and schedules | Actions → New reminder and Automations → Schedules. | Fixtures verify due reminders after a restart, separate wall-clock schedules, and replacement of duplicate workspace schedules. |
| Workflows and approvals | Run `objective <goal>` or use `plan <goal>` for a preview. Review requests under Approvals. | Fixtures verify failed commands, denied and completed approval results, and a workflow recovering as Interrupted with completed steps preserved. A new preview is available for interrupted workflows. External outcomes may need review after an unexpected shutdown. |
| Workstation, overlays and screen | System overview → Look now or the native dock. Screen watch and cloud analysis require their own settings. | Windows minimize, drag and restore checked live. Overlay, screen permission, and automation checks use fixtures. Webcam gestures need a physical gesture test. |
| Website and promo jobs | Tools → Website build or Promo slideshow. Extra render capabilities require local dependencies. | Concurrent job and output status covered by fixtures. Browser preview and full video rendering with installed production dependencies remain unverified. |
| Video learning | Watch and Learn with a video URL. Captions or analysis dependencies determine the result. | Fixtures cover missing captions, retry, and deduplicated facts. No external video or vision requests used. |
| Commerce | Connections → WooCommerce → Test connection. A configured store account is required. | Needs setup on this laptop. The disconnected-store failure path and suggestions are covered by fixtures. |
| Phone | Devices → Add device for Wi-Fi QR pairing. An Android handset is required for a native check. | Pair, chat and revoke covered by HTTP fixtures. Pairing with a physical handset remains unverified. The separate USB Android check requires ADB, which was missing. |
| Cloud sync and plugins | Workspace → Sync or Plug-ins. Sync needs a writable folder or provider. | Local sync roundtrip, redaction, conflicts and plugin approval covered by fixtures. No external sync account was exercised. |
| Other connections | Connections → Test connection for each service. | Home Assistant, Tuya, Spotify, Discord, Gmail and Alpaca report Needs setup. Instagram is unconfigured. No credentials were entered during the audit. |
| Model routing | System → Model routes. Ollama or API setup determines available routes. | Fixtures cover local-first routing, automatic fallback and starting speech before a streaming response completes. The laptop’s Ollama listener did not respond to the live status probe. Wake and memory tests used local processing. |
| Autostart and distribution | Settings → Start with Windows. Windows ZIP includes the executable and dependencies. | Registry behavior is covered by fixtures. ZIP integrity and packaged desktop are checked locally. Windows sign-in and installer upgrade remain unverified. |

Relevant suites include `tests.test_companion_continuity`, `tests.test_feature_contracts`,
`tests.test_wake_stream`, `tests.test_speaker`, `tests.test_workspace_studio`,
`tests.test_phone_companion`, `tests.test_companion_expansion` and
`tests.test_offline_delivery`.
