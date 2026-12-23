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

FORGE="$(resolve_tool forge)" || { echo "ERROR: forge not found."; exit 2; }
ANVIL="$(resolve_tool anvil)" || { echo "ERROR: anvil not found."; exit 2; }
export PATH="$(dirname "$FORGE"):$PATH"

if [ -x ".venv/Scripts/python.exe" ]; then
  PYTHON=".venv/Scripts/python.exe"
elif [ -x ".venv/bin/python" ]; then
  PYTHON=".venv/bin/python"
else
  PYTHON="$(resolve_tool python.exe || resolve_tool python || resolve_tool python3)" || {
    echo "ERROR: python not found."
    exit 2
  }
fi

echo "Using anvil: $ANVIL"
echo "Using python: $PYTHON"

ANVIL_PID=""
cleanup() {
  if [ -n "$ANVIL_PID" ]; then
    kill "$ANVIL_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

"$ANVIL" --fork-url https://sepolia.base.org --chain-id 84532 --port 8545 >/tmp/anvil_m3.log 2>&1 &
ANVIL_PID=$!
for i in $(seq 1 15); do
  if "$PYTHON" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8545', data=b'{\"jsonrpc\":\"2.0\",\"method\":\"eth_chainId\",\"params\":[],\"id\":1}')" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

"$PYTHON" -m pytest backend/tests/test_integration.py -v
echo "PASS m3"
