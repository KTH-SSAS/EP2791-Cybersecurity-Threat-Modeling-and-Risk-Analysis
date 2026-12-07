#!/usr/bin/env bash
# Starts the YACRAF Modeler local service from any folder, even when the path contains spaces.
# Usage:  bash YACRAF-Modeler/start_server.sh [--port 8765]
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$APP_DIR/.." && pwd)"
PYTHON="$REPO_DIR/YACRAF-Calculator-Tool/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "Python not found at: $PYTHON" >&2
  echo "Create the tool's virtual environment first (see YACRAF-Calculator-Tool/README.md)." >&2
  exit 1
fi
exec "$PYTHON" "$APP_DIR/server/server.py" "$@"
