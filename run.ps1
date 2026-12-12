$ErrorActionPreference = 'Stop'
# One-line launch: .\run.ps1  (installs deps on first run, then starts ZENO)
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue).Source }
if (-not $py) { throw 'python not found on PATH. Install Python 3.11+ from python.org and re-run.' }
& $py "$PSScriptRoot\zeno.py" @args
exit $LASTEXITCODE
