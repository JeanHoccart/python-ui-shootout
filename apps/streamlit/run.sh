#!/usr/bin/env bash
# Start the Helpdesk (Streamlit) in production mode.
set -euo pipefail
cd "$(dirname "$0")"
export PORT="${PORT:-8601}"
export HELPDESK_DB="${HELPDESK_DB:-$PWD/.data/helpdesk.db}"
exec uv run --frozen streamlit run asgi_app.py \
  --server.port "$PORT" \
  --server.address 0.0.0.0 \
  --server.headless true \
  --server.runOnSave false \
  --server.fileWatcherType none \
  --global.developmentMode false
