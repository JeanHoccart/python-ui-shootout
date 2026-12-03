#!/usr/bin/env bash
# Re-run the full acceptance suite against built implementations, on a fresh
# database and a port of our own (89xx; Reflex keeps 8703, baked into its
# build, so its stable copy is stopped meanwhile), one app at a time.
#
#   harness/verify.sh bretzel nicegui ...      -> results/verify/<fw>.txt
set -u
cd "$(dirname "$0")/.."
ROOT=$PWD
mkdir -p results/verify

declare -A PORT=([streamlit]=8911 [nicegui]=8912 [reflex]=8703 [fasthtml]=8914 [dash]=8915
                 [fastapi-htmx]=8916 [bretzel]=8917 [fastapi-react]=8918)

for fw in "$@"; do
    port=${PORT[$fw]}
    db=$ROOT/apps/$fw/.scratch/verify.db
    out=$ROOT/results/verify/$fw.txt
    python3 data/seed.py "$db" > /dev/null
    (cd "apps/$fw" && PORT=$port HELPDESK_DB=$db setsid ./run.sh > "$ROOT/apps/$fw/.scratch/verify-server.log" 2>&1 < /dev/null &)
    for _ in $(seq 1 120); do
        curl -s -o /dev/null -m 2 "http://127.0.0.1:$port/login" && break
        sleep 1
    done
    (cd acceptance && HELPDESK_URL=http://127.0.0.1:$port HELPDESK_DB=$db \
        timeout 1200 uv run pytest -q -p no:cacheprovider -rfE 2>&1 | tail -25) > "$out"
    pid=$(ss -ltnp | grep ":$port " | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)
    [ -n "$pid" ] && kill -- -"$(ps -o pgid= -p "$pid" | tr -d ' ')" 2>/dev/null
    fuser -k "$port/tcp" 2>/dev/null
    echo "$(date '+%T') $fw: $(tail -1 "$out")"
done
