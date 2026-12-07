#!/usr/bin/env bash
set -euo pipefail
trap 'echo "FAIL m1"' ERR

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ -f "contracts/foundry.toml" ]; then
  cd contracts
elif [ ! -f "foundry.toml" ]; then
  echo "Missing foundry.toml (expected in contracts/ or repo root)"
  exit 1
fi

forge test -vvv
forge coverage

echo "PASS m1"
