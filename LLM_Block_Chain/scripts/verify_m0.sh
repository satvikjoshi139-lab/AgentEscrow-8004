#!/usr/bin/env bash
set -euo pipefail
trap 'echo "FAIL m0"' ERR

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

for req in requirements.txt .env.example .gitignore PROGRESS.md; do
  [ -f "$req" ] || { echo "Missing required scaffold file: $req"; exit 1; }
done

if [ -f "contracts/foundry.toml" ]; then
  (cd contracts && forge build)
elif [ -f "foundry.toml" ]; then
  forge build
else
  echo "Missing foundry.toml (expected in contracts/ or repo root)"
  exit 1
fi

if [ -f "frontend/package.json" ]; then
  (cd frontend && npm run build)
elif [ -f "package.json" ]; then
  npm run build
else
  echo "Missing frontend/package.json"
  exit 1
fi

echo "PASS m0"
