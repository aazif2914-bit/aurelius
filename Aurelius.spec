# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec for AURELIUS.exe (Windows one-click portable).

Build:  pip install pyinstaller && pyinstaller Aurelius.spec
Output: dist/Aurelius/Aurelius.exe  (console app; e.g. Aurelius.exe "system status")
The spec bundles the aurelius package, SAPI helper scripts, assets and
config examples. Optional engines (edge-tts/piper/playwright/vosk) are
imported lazily and install on demand inside the app's voice setup.
"""
from PyInstaller.utils.hooks import collect_submodules

datas = [
    ("assets/logo.png", "assets"),
    ("config/config.example.json", "config"),
    ("config/voices.example.json", "config"),
    ("aurelius/sapi_synth.ps1", "aurelius"),
    ("aurelius/sapi_reco.ps1", "aurelius"),
    ("README.md", "."),
    ("docs/USAGE.md", "docs"),
]
hidden = collect_submodules("aurelius") + ["PIL.Image", "PIL.ImageDraw"]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Aurelius",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon="assets/logo.png",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Aurelius",
)
