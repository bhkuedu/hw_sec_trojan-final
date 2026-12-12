#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "error: $PYTHON not found." >&2
  echo "Install Python 3.10+ and rerun, or use nix-shell." >&2
  exit 1
fi

unset PYTHONPATH

"$PYTHON" -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo
echo "venv ready. Activate it with:"
echo "  . .venv/bin/activate"
