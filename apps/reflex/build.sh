#!/usr/bin/env bash
# One-time build: install the pinned Python deps, compile the Reflex app and
# build the production frontend bundle (React Router + Vite) into .web/build.
set -euo pipefail
cd "$(dirname "$0")"
export REFLEX_DIR="$PWD/.reflex"  # Reflex keeps its bun/node tooling here, not in ~/.local
PORT="${PORT:-8603}"
uv sync --frozen
REFLEX_FRONTEND_PORT="$PORT" REFLEX_BACKEND_PORT="$PORT" \
  uv run --frozen reflex export --frontend-only --no-zip --env prod
echo "Frontend bundle: $(du -sh .web/build/client | cut -f1) on disk"
