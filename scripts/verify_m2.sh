#!/usr/bin/env bash
set -euo pipefail

# --- Tool resolution (Git Bash on Windows does not inherit PowerShell PATH) ---
resolve_tool() {
  local name="$1"
  local candidate
  candidate="$(command -v "$name" 2>/dev/null)" && { echo "$candidate"; return 0; }
  candidate="$(command -v "${name}.exe" 2>/dev/null)" && { echo "$candidate"; return 0; }
  for p in "$USERPROFILE/.foundry/bin/${name}.exe" \
           "$HOME/.foundry/bin/${name}.exe" \
           "/c/Users/$USERNAME/.foundry/bin/${name}.exe"; do
    [ -x "$p" ] && { echo "$p"; return 0; }
  done
  return 1
}

FORGE="$(resolve_tool forge)" || {
  echo "ERROR: forge not found."
  echo "Install Foundry (https://book.getfoundry.sh) or set FORGE env var."
  exit 2
}
CAST="$(resolve_tool cast)" || {
  echo "ERROR: cast not found."
  exit 2
}
export PATH="$(dirname "$FORGE"):$PATH"

PYTHON="$(resolve_tool python.exe || resolve_tool python || resolve_tool python3)" || {
  echo "ERROR: python not found."
  exit 2
}
"$PYTHON" -m pytest --version >/dev/null 2>&1 || {
  echo "ERROR: pytest not installed in active Python ($PYTHON)."
  exit 2
}

echo "Using forge: $FORGE"
echo "Using python: $PYTHON"
# --- end tool resolution ---

if [ ! -f "backend/app/checker.py" ]; then
  echo "M2 not yet runnable (checker.py missing)"
  exit 0
fi
"$PYTHON" -m pytest backend/tests/test_checker.py -v
echo "PASS m2"
