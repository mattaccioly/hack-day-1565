#!/bin/sh
set -eu

# One process keeps the replay clock and in-memory caches consistent.
exec python -m uvicorn monitor_rt.api:app \
    --host 0.0.0.0 --port "${PORT:-8001}" --workers 1
