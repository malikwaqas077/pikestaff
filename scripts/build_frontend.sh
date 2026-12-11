#!/usr/bin/env bash
# Build the React app and place it where FastAPI serves it.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd frontend && npm ci --silent && npm run build --silent)
rm -rf backend/app/static
cp -r frontend/dist backend/app/static
echo "Front end built into backend/app/static"
