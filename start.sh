#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

# Build frontend dist if missing and frontend project exists
if [[ -f "$SCRIPT_DIR/frontend/package.json" && ! -f "$SCRIPT_DIR/frontend/dist/index.html" ]]; then
  echo "[PantryBridge] Building frontend bundle..."
  if [[ -d "$SCRIPT_DIR/frontend/node_modules" ]]; then
    (cd "$SCRIPT_DIR/frontend" && npm run build)
  elif command -v npm >/dev/null 2>&1; then
    (cd "$SCRIPT_DIR/frontend" && npm ci && npm run build)
  else
    echo "[PantryBridge] WARNING: npm not found; starting API without frontend dist."
  fi
fi

mkdir -p "${DATA_DIR:-$SCRIPT_DIR/data}"

echo "[PantryBridge] Starting server on http://${HOST}:${PORT}"
exec python3 -m uvicorn backend.main:app --host "$HOST" --port "$PORT"
