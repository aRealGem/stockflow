#!/usr/bin/env bash
set -euo pipefail

# Create & activate venv
python3 -m venv .venv
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" || "$OSTYPE" == "cygwin" ]]; then
  source .venv/Scripts/activate
else
  source .venv/bin/activate
fi

python3 -m pip install -U pip
pip install -r requirements.txt

# Run the test suite
pytest -q
