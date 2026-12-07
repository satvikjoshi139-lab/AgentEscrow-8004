#!/usr/bin/env bash
set -euo pipefail
trap 'echo "FAIL m6"' ERR

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

[ -f "docker-compose.yml" ] || { echo "Missing docker-compose.yml"; exit 1; }
[ -f "README.md" ] || { echo "Missing README.md"; exit 1; }

docker compose config >/dev/null
docker compose up -d --build
trap 'docker compose down >/dev/null 2>&1 || true; echo "FAIL m6"' ERR

sleep 5
docker compose ps

if [ -x "scripts/e2e_verify.sh" ]; then
  ./scripts/e2e_verify.sh
elif [ -f "scripts/e2e_verify.py" ]; then
  PYTHON_BIN="python"
  command -v python3 >/dev/null 2>&1 && python3 --version >/dev/null 2>&1 && PYTHON_BIN="python3"
  "$PYTHON_BIN" scripts/e2e_verify.py
fi

docker compose down >/dev/null 2>&1 || true

echo "PASS m6"
