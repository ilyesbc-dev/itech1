#!/usr/bin/env bash
# Start UniPlan AI offline. The API listens on 127.0.0.1 only.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" == "--desktop" ]]; then
  cd desktop && exec npx electron .
fi
cd backend && exec ../.venv/bin/python -m app.main
