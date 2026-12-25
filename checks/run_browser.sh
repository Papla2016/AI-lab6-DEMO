#!/usr/bin/env bash
# Launch only a disposable local instance.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPORA_HOME="$(mktemp -d)"
export OPORA_URL=http://127.0.0.1:8027
echo "Учебный пакет $OPORA_HOME"
python3 -m checks.calendar17 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..50}; do
    kill -0 "$pid"
    if curl -sf "$OPORA_URL/" >/dev/null; then break; fi
    sleep .2
done
kill -0 "$pid"
python3 -m checks.workspace
python3 -u checks/browser.py
python3 -m opora.archive backup "$OPORA_HOME" "$OPORA_HOME/copy"
python3 -m opora.archive restore "$OPORA_HOME/copy" "$OPORA_HOME/restored"
