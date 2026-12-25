#!/bin/sh
# Runs the app without Docker: SQLite, and the development ledger, which is not a blockchain. Ctrl+C stops it.
set -eu
cd "$(dirname "$0")/.."
root=$PWD
python=${PYTHON:-python3}
"$python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Python 3.12 or newer is needed. Set PYTHON to its path, or use Docker."; exit 1; }
command -v npm >/dev/null || { echo "Node.js 22 or newer is needed."; exit 1; }
sh scripts/setup.sh

[ -d backend/.venv ] || "$python" -m venv backend/.venv
backend/.venv/bin/python -m pip install --quiet --disable-pip-version-check -r backend/requirements.txt
[ -d frontend/node_modules ] || (cd frontend && npm ci --no-audit --no-fund)

(cd "$root/backend" && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
api=$!
trap 'kill "$api" 2>/dev/null || true' EXIT
trap 'exit 130' INT TERM
echo "Open http://127.0.0.1:5173 (API documentation: http://127.0.0.1:8000/api/docs)"
cd "$root/frontend" && npm run dev
