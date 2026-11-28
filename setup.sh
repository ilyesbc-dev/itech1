#!/usr/bin/env bash
# One-time setup (needs internet once to download open-source packages; runs fully offline afterwards).
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
(cd frontend && npm ci || npm install) && (cd frontend && npm run build)
(cd desktop && npm install)
echo "Setup complete. Start with: scripts/start.sh  (browser)  or  scripts/start.sh --desktop"
