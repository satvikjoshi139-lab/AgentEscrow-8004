#!/usr/bin/env bash
set -euo pipefail
trap 'echo "FAIL m4"' ERR

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR/frontend"

npm run build

echo "PASS m4"
