#!/usr/bin/env bash
# Start the Helpdesk (Dash) in production mode: gunicorn, no debug, no reload.
set -euo pipefail
cd "$(dirname "$0")"

export PORT="${PORT:-8605}"
export HELPDESK_DB="${HELPDESK_DB:-$PWD/.data/helpdesk.db}"

# Every gunicorn worker must sign sessions with the same key.
if [ -z "${HELPDESK_SECRET:-}" ]; then
    mkdir -p .data
    [ -s .data/secret_key ] || head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > .data/secret_key
    HELPDESK_SECRET="$(cat .data/secret_key)"
    export HELPDESK_SECRET
fi

exec uv run --frozen --no-dev gunicorn --config gunicorn.conf.py helpdesk.app:server
