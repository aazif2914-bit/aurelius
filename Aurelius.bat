@echo off
rem Double-click launch: installs deps on first run, then starts AURELIUS.
cd /d "%~dp0"
where python >nul 2>nul && python aurelius.py %*
if errorlevel 1 python aurelius.py %*
pause
