#!/bin/bash
# Double-click to start Lumen. Closing this window stops it (and the lights go dark).
HERE="$(cd "$(dirname "$0")" && pwd)"
PY=""
for cand in "$HERE/.venv/bin/python" "$HERE/../.venv/bin/python"; do
  [ -x "$cand" ] && PY="$cand" && break
done
if [ -z "$PY" ]; then
  echo "Could not find the Python environment (.venv)."
  echo "Create one with:  python3 -m venv .venv && .venv/bin/pip install -r lumen/requirements.txt"
  read -r -p "Press Return to close."
  exit 1
fi
PORT="${LUMEN_PORT:-8080}"
(sleep 2; open "http://127.0.0.1:$PORT") &
exec caffeinate -is "$PY" "$HERE/server.py" "$@"
