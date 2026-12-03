#!/usr/bin/env bash
# One-time build: dependencies, vendored assets, compiled stylesheet.
set -euo pipefail
cd "$(dirname "$0")"
uv sync --frozen
# Bretzel's asset command (named in its startup warning): it vendors the
# third-party scripts into ./.bretzel/vendor/ so no page ever reaches a CDN.
uv run --frozen python -m bretzel.render.vendor
# Compile the Tailwind sheet now rather than at the first start.
uv run --frozen python -m helpdesk.prebuild
