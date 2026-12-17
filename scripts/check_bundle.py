"""Frozen-bundle smoke check: fail loudly if the exe lost a lazy engine.

Usage: python scripts/check_bundle.py <dist/Zeno folder>
Exits 1 listing every missing piece (the missing-edge_tts class of bug
silently degraded the shipped exe to the SAPI fallback voice).
"""
from __future__ import annotations

import sys
from pathlib import Path


def check_bundle(root: Path) -> list[str]:
    problems: list[str] = []
    if not (root / "Zeno.exe").is_file():
        problems.append("Zeno.exe missing")
    internal = root / "_internal"
    if not internal.is_dir():
        return problems + ["_internal directory missing"]
    required_dirs = ["edge_tts", "aiohttp", "numpy", "zeno"]
    for name in required_dirs:
        if not (internal / name).is_dir():
            problems.append(f"_internal/{name} missing")
    if not any(internal.glob("*miniaudio*")):
        problems.append("_internal/miniaudio missing")
    for rel in ("zeno/sapi_worker.ps1", "zeno/sapi_synth.ps1", "config/persona.md"):
        if not (internal / rel).is_file():
            problems.append(f"_internal/{rel} missing")
    return problems


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path("dist/Zeno")
    problems = check_bundle(root)
    if problems:
        print(f"BUNDLE CHECK FAILED for {root}:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"BUNDLE CHECK PASSED for {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
