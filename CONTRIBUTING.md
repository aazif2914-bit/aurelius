# Contributing to AURELIUS

Thanks for your interest. AURELIUS is a lightweight, local-first personal
AI agent — contributions that keep it light and honest are very welcome.

## Setup

```powershell
.\run.ps1          # Windows (macOS/Linux: ./run.sh)
```

Core dependencies are deliberately few (`requests`, `Pillow`). Optional
capabilities (Edge neural voices, Piper, OCR, YouTube transcripts) live in
`requirements-optional.txt` and must stay optional — the core must run
without them.

## Before opening a PR

```powershell
python -m unittest discover -s tests
python -m compileall -q aurelius main.py aurelius.py
```

- Keep the laptop-light rule: no heavy frameworks, no background daemons
  beyond the optional scheduler tick.
- Features must degrade gracefully (missing key/binary/network → honest
  fallback message, never a crash).
- Powerful or irreversible actions must go through the approvals queue.
- Never commit secrets: keys belong in `config/keys.json` (git-ignored)
  or environment variables.
- No copied code, prompts, or assets from other projects — see
  `PROVENANCE.md`. Original work only, MIT licensed.

## Reporting bugs

Open an issue with: what you ran, what you expected, what happened, and
the relevant terminal output (remove any keys first). Security issues:
see `SECURITY.md`.
