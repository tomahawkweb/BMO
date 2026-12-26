#!/bin/bash
# Download the offline wake-word model used by the Android companion.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ASSET_DIR="$ROOT/android/app/src/main/assets"
MODEL_DIR="$ASSET_DIR/model-en-us"
ZIP="/tmp/vosk-model-small-en-us-0.15.zip"

if [[ -f "$MODEL_DIR/am/final.mdl" ]]; then
  echo "Wake-word model already present."
  exit 0
fi

mkdir -p "$ASSET_DIR"
curl -L --fail -o "$ZIP" https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
rm -rf /tmp/vosk-unpack "$MODEL_DIR"
mkdir -p /tmp/vosk-unpack
unzip -q "$ZIP" -d /tmp/vosk-unpack
mv /tmp/vosk-unpack/vosk-model-small-en-us-0.15 "$MODEL_DIR"
printf 'bmo-vosk-small-en-us-0.15\n' > "$MODEL_DIR/uuid"
echo "Prepared $MODEL_DIR"
