#!/bin/bash
# Start the local BMO service so the Android companion can reach it.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -x "$ROOT/backend/.venv/bin/python" ]]; then
  echo "BMO cannot find backend/.venv."
  echo "From the project folder, run: python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt"
  exit 1
fi

HOST="${BMO_HOST:-0.0.0.0}"
PORT="${BMO_PORT:-8788}"
LAN="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
echo "BMO service: http://127.0.0.1:${PORT}/api/health"
echo "Android emulator: http://10.0.2.2:${PORT}"
if [[ -n "$LAN" ]]; then
  echo "Surface Duo / phone: http://${LAN}:${PORT}"
  echo "On the Duo, open Settings and set Local service to that address."
  echo "If the Duo is on USB and Wi-Fi cannot reach this Mac:"
  echo "  adb reverse tcp:${PORT} tcp:${PORT}"
  echo "  then use http://127.0.0.1:${PORT} in the app."
else
  echo "Surface Duo / phone: use this computer's LAN address on port ${PORT}."
fi
cd "$ROOT/backend"
exec "$ROOT/backend/.venv/bin/python" -m bmo serve --host "$HOST" --port "$PORT"
