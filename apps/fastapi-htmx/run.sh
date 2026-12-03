#!/usr/bin/env bash
# Start the Helpdesk in production mode (no reload, no debug) on 0.0.0.0:$PORT.
set -euo pipefail
cd "$(dirname "$0")"
export PORT="${PORT:-8606}"
export HELPDESK_DB="${HELPDESK_DB:-$PWD/.data/helpdesk.db}"
uv sync --frozen --no-dev --quiet
exec uv run --frozen --no-sync uvicorn app.main:app --host 0.0.0.0 --port "$PORT" \
    --workers 1 --no-access-log --proxy-headers --timeout-graceful-shutdown 3
