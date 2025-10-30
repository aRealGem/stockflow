#!/usr/bin/env bash
set -euo pipefail

# Run full test suite including optional network auth tests.
# Extra args are passed to pytest.

# Resolve repository root (parent of this script's directory)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

cd "${ROOT_DIR}"

# Activate or create venv
if [[ -z "${VIRTUAL_ENV:-}" ]]; then
  if [[ ! -d .venv ]]; then
    python3 -m venv .venv
  fi
  case "${OSTYPE:-}" in
    msys*|win32*|cygwin*) source .venv/Scripts/activate ;;
    *)                    source .venv/bin/activate     ;;
  esac
fi

if ! command -v pytest >/dev/null 2>&1; then
  python3 -m pip install -U pip >/dev/null
  pip install -r requirements.txt >/dev/null
fi

# Ensure package imports work
export PYTHONPATH="${ROOT_DIR}"
export STOCKFLOW_NETWORK_TESTS=1

echo "Running full test suite (including network auth tests)..."
pytest -q "$@" | cat

