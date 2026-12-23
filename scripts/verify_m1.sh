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

echo "Using forge: $FORGE"
"$FORGE" --version | head -1
# --- end tool resolution ---

if [ ! -f "contracts/src/AgentEscrowV2.sol" ]; then
  echo "M1 not yet runnable (AgentEscrowV2.sol missing)"
  exit 0
fi
cd contracts
"$FORGE" test -vvv --match-contract AgentEscrowV2
echo "PASS m1"
