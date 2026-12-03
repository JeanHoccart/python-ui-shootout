#!/usr/bin/env bash
# Start the Helpdesk in production mode (no reload, no browser) on 0.0.0.0:$PORT.
set -euo pipefail
cd "$(dirname "$0")"
export PORT="${PORT:-8602}"
export HELPDESK_DB="${HELPDESK_DB:-$PWD/.data/helpdesk.db}"
exec uv run --frozen python main.py
