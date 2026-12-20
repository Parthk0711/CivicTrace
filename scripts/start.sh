#!/bin/sh
set -eu
export PYTHONPATH="./backend${PYTHONPATH:+:$PYTHONPATH}"
python -m app.bootstrap
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --workers 1 --limit-concurrency 16
