#!/bin/bash
# Start Music Assistant for BMO music playback.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running. Start Docker Desktop, then run this again."
  exit 1
fi

mkdir -p "$ROOT/BMO/data/music" "$ROOT/BMO/data/music-assistant"
docker compose -f "$ROOT/docker/music-assistant-compose.yml" up -d
echo "Music Assistant: http://127.0.0.1:8095"
echo "YouTube Music PO Token server: http://127.0.0.1:4416"
echo "On this Mac, BMO talks to Music Assistant at that address."
