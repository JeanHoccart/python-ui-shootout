#!/usr/bin/env bash
# Production server: no reload, no debug, compiled CSS, vendored scripts.
set -euo pipefail
cd "$(dirname "$0")"
export HELPDESK_DB="${HELPDESK_DB:-$PWD/.data/helpdesk.db}"
exec uv run --frozen uvicorn helpdesk.main:app --host 0.0.0.0 --port "${PORT:-8607}" \
  --no-access-log --log-level warning
