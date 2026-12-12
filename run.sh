#!/usr/bin/env bash
# One-line launch: ./run.sh   (installs deps on first run, then starts ZENO)
set -e
cd "$(dirname "$0")"
exec python3 zeno.py "$@"
