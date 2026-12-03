#!/usr/bin/env bash
# One-time build: the Python env from uv.lock, then the React app from package-lock.json.
# Node is only needed here; at runtime FastAPI serves frontend/dist.
set -euo pipefail
cd "$(dirname "$0")"
uv sync --frozen --no-dev

cd frontend
build='npm ci --no-audit --no-fund && npm run build'
# Vite 8 (rolldown) needs Node >= 22.12. If the system Node 22 is older, run the same
# npm under a pinned Node 22 LTS fetched by npx (build time only).
if node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=12)?0:1)'; then
  bash -c "$build"
else
  echo "Node $(node --version) is older than 22.12: building with node@22.23.3 via npx" >&2
  npx --yes -p node@22.23.3 -c "$build"
fi
