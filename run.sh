#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
if [ -x .venv/bin/python ]; then PYTHON=.venv/bin/python; else PYTHON=python3; fi
if ! "$PYTHON" -c "import fastapi, uvicorn, pydantic, httpx; from pydantic import ConfigDict, StringConstraints" 2>/dev/null; then
  python3 -m venv .venv
  PYTHON=.venv/bin/python
  "$PYTHON" -m pip install -r requirements.txt
fi
exec "$PYTHON" -m uvicorn kit.app:app --host "${HOST:-127.0.0.1}" --port "${PORT:-3002}" --no-proxy-headers --no-access-log
