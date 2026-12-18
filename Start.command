#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then
  for py in python3.14 python3.13 python3.12 python3; do
    if "$py" -c 'import sys; assert sys.version_info >= (3,12)' 2>/dev/null; then
      "$py" -m venv .venv
      break
    fi
  done
fi
[[ -x .venv/bin/python ]] || { echo "Установите Python 3.14 с python.org"; exit 1; }
if [[ ! -x .venv/bin/hh-applicant-tool || pyproject.toml -nt .venv/bin/hh-applicant-tool ]]; then
  .venv/bin/python -m pip install -e .
fi
exec .venv/bin/python panel.py
