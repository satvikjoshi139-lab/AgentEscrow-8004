#!/usr/bin/env bash
set -uo pipefail

MISSING=0

pwd
ls -la
git rev-parse --is-inside-work-tree 2>&1 || echo "NOT_A_GIT_REPO"

if command -v forge >/dev/null 2>&1; then
  forge --version 2>&1
else
  echo "MISSING:foundry"
  MISSING=1
fi

if command -v node >/dev/null 2>&1; then
  node --version 2>&1
else
  echo "MISSING:node"
  MISSING=1
fi

if command -v npm >/dev/null 2>&1; then
  npm --version 2>&1
else
  echo "MISSING:npm"
  MISSING=1
fi

PYTHON_BIN=""
if command -v python3 >/dev/null 2>&1 && python3 --version >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1 && python --version >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

if [ -n "$PYTHON_BIN" ]; then
  "$PYTHON_BIN" --version 2>&1
  if "$PYTHON_BIN" -m pip --version >/dev/null 2>&1; then
    "$PYTHON_BIN" -m pip --version 2>&1
  else
    echo "MISSING:pip"
    MISSING=1
  fi
else
  echo "MISSING:python"
  echo "MISSING:pip"
  MISSING=1
fi

if command -v docker >/dev/null 2>&1; then
  docker --version 2>&1
else
  echo "MISSING:docker"
  MISSING=1
fi

if docker compose version >/dev/null 2>&1; then
  docker compose version 2>&1
else
  echo "MISSING:compose"
  MISSING=1
fi

exit "$MISSING"
