#!/usr/bin/env bash
# Launch the VIctory-Tux Linux graphical launcher without leaving bytecode caches
# inside the repository directory.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"

export PYTHONDONTWRITEBYTECODE=1

PYTHON_BIN="${VICTORY_PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Error: python3 is required to run the VIctory-Tux GUI launcher." >&2
  exit 1
fi

export VICTORY_REPO_ROOT="${VICTORY_REPO_ROOT:-$REPO_ROOT}"
exec "$PYTHON_BIN" "$SCRIPT_DIR/victory-launcher.py" "$@"
