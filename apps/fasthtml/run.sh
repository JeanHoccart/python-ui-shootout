#!/usr/bin/env bash
# Start the Helpdesk (FastHTML) in production mode: uvicorn, no reload, no debug.
#   PORT (default 8604), HELPDESK_DB (default .data/helpdesk.db), HELPDESK_SECRET (optional session key)
set -euo pipefail
cd "$(dirname "$0")"
export HELPDESK_DB="${HELPDESK_DB:-$PWD/.data/helpdesk.db}"
exec uv run --frozen --no-dev uvicorn main:app --host 0.0.0.0 --port "${PORT:-8604}" \
    --workers 1 --no-access-log --timeout-graceful-shutdown 3 --log-level warning
