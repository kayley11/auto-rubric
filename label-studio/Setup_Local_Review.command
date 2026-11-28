#!/bin/zsh
set -e
cd "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
  else
    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
  fi
fi
.venv/bin/python scripts/setup_local.py
