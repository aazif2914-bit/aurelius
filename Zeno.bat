@echo off
rem Double-click launch: installs deps on first run, then starts ZENO.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    py -3 "%~dp0zeno.py" %*
) else (
    python "%~dp0zeno.py" %*
)
if errorlevel 1 pause
