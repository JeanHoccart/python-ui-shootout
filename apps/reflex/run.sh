#!/usr/bin/env bash
# Production server: Granian serving the Reflex backend (websocket + uploads +
# /files) and the frontend bundle produced by ./build.sh, on one port.
set -euo pipefail
cd "$(dirname "$0")"
export REFLEX_DIR="$PWD/.reflex"  # Reflex keeps its bun/node tooling here, not in ~/.local
PORT="${PORT:-8603}"
export HELPDESK_DB="${HELPDESK_DB:-$PWD/.data/helpdesk.db}"
export REFLEX_ENV_MODE=prod
# What `reflex run --env prod --single-port` sets for its Granian worker, minus the
# compile and Vite build it would redo on every start (./build.sh did them once):
export __REFLEX_SKIP_COMPILE=true
export __REFLEX_MOUNT_FRONTEND_COMPILED_APP=true
export REFLEX_FRONTEND_PORT="$PORT" REFLEX_BACKEND_PORT="$PORT"
if [ ! -f .web/build/client/index.html ]; then
  echo "No frontend build found: run ./build.sh first" >&2
  exit 1
fi
exec uv run --frozen granian --interface asgi --factory --host 0.0.0.0 --port "$PORT" \
  --workers 1 --log-level warning helpdesk.helpdesk:app
