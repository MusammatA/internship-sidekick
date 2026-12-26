#!/bin/sh
# One-step install for macOS and Linux:   ./install.sh
# Finds Python 3.9+, makes a private environment in .venv, installs the 3 small packages, then starts the guided setup.
set -e
cd "$(dirname "$0")"
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.9 or newer is needed."
  echo "  macOS:  install it from https://www.python.org/downloads/  (or: brew install python)"
  echo "  Linux:  sudo apt install python3 python3-venv   (or your distro's equivalent)"
  exit 1
fi
echo "Using $($PY --version)"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
echo "Installed."
exec .venv/bin/python -m sidekick setup
