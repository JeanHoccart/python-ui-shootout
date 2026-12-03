#!/usr/bin/env bash
# Production server: FastAPI serves the JSON API, the SSE stream and the built React app.
set -euo pipefail
cd "$(dirname "$0")"
: "${HELPDESK_DB:?set HELPDESK_DB to the SQLite database path}"
export HELPDESK_DB="$(realpath "$HELPDESK_DB")"
PORT="${PORT:-8608}"
[ -f frontend/dist/index.html ] || { echo "frontend/dist missing: run ./build.sh first" >&2; exit 1; }
exec uv run --frozen --no-dev uvicorn helpdesk.main:app \
  --host 0.0.0.0 --port "$PORT" --workers 1 --no-access-log --timeout-graceful-shutdown 3
