#!/usr/bin/env bash
set -euo pipefail
trap 'echo "FAIL m3"' ERR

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

"$PYTHON_BIN" -m pytest backend/tests -v

PORT="${VERIFY_PORT:-18000}"
PYTHONPATH="${ROOT_DIR}/backend:${PYTHONPATH:-}" "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" &
UVICORN_PID=$!
cleanup() {
  kill "$UVICORN_PID" >/dev/null 2>&1 || true
}
trap cleanup EXIT

HEALTH_OK=0
for _ in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
    HEALTH_OK=1
    break
  fi
  sleep 0.5
done

[ "$HEALTH_OK" -eq 1 ] || { echo "/health did not respond on port $PORT"; exit 1; }
curl -fsS "http://127.0.0.1:${PORT}/health"

DB_COUNT=$("$PYTHON_BIN" -c "
import glob, sqlite3, sys
dbs = glob.glob('**/*.db', recursive=True)
if not dbs:
    print('NO_DB_FOUND', file=sys.stderr)
    sys.exit(1)
conn = sqlite3.connect(dbs[0])
tables = [r[0] for r in conn.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall()]
if not tables:
    print('NO_TABLES_FOUND', file=sys.stderr)
    sys.exit(1)
total = sum(conn.execute(f'SELECT COUNT(*) FROM \"{t}\"').fetchone()[0] for t in tables)
print(total)
")
echo "SQLite total rows across tables: $DB_COUNT"

echo "PASS m3"
