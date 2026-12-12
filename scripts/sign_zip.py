#!/usr/bin/env python3
"""Write a release ZIP checksum next to Downloads/ZENO.zip (not a signature).

Usage: python scripts/sign_zip.py [path-to-zip] [out-sums]
Consumers verify with:  sha256sum -c SHA256SUMS   (or PowerShell Get-FileHash)
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    zip_path = Path(argv[0]) if argv else Path.home() / "Downloads" / "ZENO.zip"
    out = Path(argv[1]) if len(argv) > 1 else zip_path.parent / "SHA256SUMS"
    if not zip_path.exists():
        print(f"zip not found: {zip_path}")
        return 1
    digest = sha256_of(zip_path)
    out.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    print(f"wrote {out}: {digest}  {zip_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
