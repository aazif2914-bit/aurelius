# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec for ZENO.exe (Windows one-click portable).

Build:  pip install pyinstaller && pyinstaller Zeno.spec
Output: dist/Zeno/Zeno.exe  (console app; e.g. Zeno.exe "system status")
The spec bundles the zeno package, SAPI helper scripts, assets and
config examples. Optional engines (edge-tts/piper/playwright/vosk) are
imported lazily and install on demand inside the app's voice setup.
"""
from PyInstaller.utils.hooks import collect_submodules

datas = [
    ("zeno/ui", "zeno/ui"),
    ("assets/fonts", "assets/fonts"),
    ("assets/mark.svg", "assets"),
    ("assets/core.svg", "assets"),
    ("assets/logo.png", "assets"),
    ("config/config.example.json", "config"),
    ("config/voices.example.json", "config"),
    ("zeno/sapi_synth.ps1", "zeno"),
    ("zeno/sapi_reco.ps1", "zeno"),
    ("README.md", "."),
    ("docs/USAGE.md", "docs"),
]
hidden = collect_submodules("zeno") + ["PIL.Image", "PIL.ImageDraw"]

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
    name="Zeno",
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
    name="Zeno",
)
