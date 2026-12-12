@echo off
rem Double-click launch: installs deps on first run, then starts ZENO.
cd /d "%~dp0"
where python >nul 2>nul && python zeno.py %*
if errorlevel 1 python zeno.py %*
pause
