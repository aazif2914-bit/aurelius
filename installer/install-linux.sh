#!/usr/bin/env bash
# Linux installer for ZENO: sets up .venv, installs core dependencies,
# and creates a desktop application entry (~/.local/share/applications/zeno.desktop).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required (Python 3.11+)." >&2
  exit 1
fi

echo "[zeno-linux] Bootstrapping virtual environment..."
python3 zeno.py --no-launch

APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APP_DIR"
cat > "$APP_DIR/zeno.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ZENO
Comment=Local-first desktop AI co-pilot
Exec=$ROOT/.venv/bin/python $ROOT/main.py
Path=$ROOT
Icon=$ROOT/assets/logo.png
Terminal=false
Categories=Utility;Development;
EOF

echo "[zeno-linux] Installed desktop entry: $APP_DIR/zeno.desktop"
echo "[zeno-linux] Launch anytime with: ./run.sh"
