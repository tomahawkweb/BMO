#!/bin/sh
# Start BMO on Railway or any host that injects PORT.
set -eu

PORT="${PORT:-${BMO_PORT:-8788}}"
HOST="${BMO_HOST:-0.0.0.0}"

PYTHON_BIN="${PYTHON:-python}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN=python3
fi

exec "$PYTHON_BIN" -m bmo serve --host "$HOST" --port "$PORT"
