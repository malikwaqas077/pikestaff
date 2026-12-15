#!/usr/bin/env bash
# Serve the current branch on loopback with separate synthetic interview data.
set -eu
cd "$(dirname "$0")/.."
root="$PWD"
if [ ! -x backend/.venv/bin/python ]; then (cd backend && uv sync --frozen); fi
if [ ! -x frontend/node_modules/.bin/vite ]; then (cd frontend && npm ci); fi
(cd frontend && npm run build)
cd backend
export PIKE_STATIC_DIR="$root/frontend/dist"
export PIKE_DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/pikequote-interview"
export PIKE_DB_URL="sqlite:///$PIKE_DATA_DIR/pikequote.db"
export PIKE_BASE_PATH="" PIKE_SYNTHETIC_COUNT=200 PIKE_DEMO=1
echo 'Open http://127.0.0.1:8515/#/lab/review'
exec .venv/bin/python -m uvicorn app.main:app_factory --factory --host 127.0.0.1 --port 8515
