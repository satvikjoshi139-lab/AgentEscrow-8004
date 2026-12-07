#!/usr/bin/env bash
set -euo pipefail
trap 'echo "FAIL m5"' ERR

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN=""
if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
elif [ -x ".venv/Scripts/python.exe" ]; then
  PYTHON_BIN=".venv/Scripts/python.exe"
elif command -v python3 >/dev/null 2>&1 && python3 --version >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1 && python --version >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "No working Python interpreter found"
  exit 1
fi

HELP_RAN=0
for dir in sybil-harness benchmark threat-model; do
  [ -d "$dir" ] || { echo "Missing directory: $dir"; exit 1; }
  while IFS= read -r -d '' pyfile; do
    if grep -qE "argparse|click|typer|__main__" "$pyfile"; then
      "$PYTHON_BIN" "$pyfile" --help >/dev/null
      HELP_RAN=$((HELP_RAN + 1))
    fi
  done < <(find "$dir" -maxdepth 3 -name "*.py" -print0)
done

[ "$HELP_RAN" -gt 0 ] || { echo "No CLI entrypoint responded to --help"; exit 1; }

CSV_COUNT=$(find benchmark/results -maxdepth 2 -name "*.csv" -size +0c | wc -l | tr -d ' ')
[ "$CSV_COUNT" -gt 0 ] || { echo "No non-empty CSVs found in benchmark/results/"; exit 1; }

echo "PASS m5"
