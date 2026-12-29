#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d "apps/web/dist" ]; then
  echo "Building React web app..."
  (cd apps/web && bun run build)
fi

echo "Starting PantryBridge India on http://127.0.0.1:${PORT:-8010}"
cd backend
exec python3 -m uvicorn main:app --host 127.0.0.1 --port "${PORT:-8010}"
