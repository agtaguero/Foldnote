#!/usr/bin/env bash
set -eu
umask 077
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then PYTHON=.venv/bin/python; else PYTHON=python3; fi
exec "$PYTHON" manage.py "$@"
