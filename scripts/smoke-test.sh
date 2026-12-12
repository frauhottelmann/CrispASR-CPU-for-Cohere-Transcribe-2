#!/usr/bin/env bash
# Smoke test after `docker compose up -d`: health, HTTP transcription, Wyoming port.
# Usage: scripts/smoke-test.sh [audio.wav] [host]
set -euo pipefail
WAV="${1:-}"; HOST="${2:-localhost}"

echo "1) Health ..."
curl -fsS "http://$HOST:8080/health" && echo

if [ -n "$WAV" ]; then
  echo "2) Transcribing $WAV ..."
  time curl -fsS -F model=x -F language=de -F "file=@$WAV" "http://$HOST:8080/v1/audio/transcriptions"
  echo
else
  echo "2) Skipped (no WAV file given: scripts/smoke-test.sh test.wav)"
fi

echo "3) Wyoming port 10300 ..."
if (exec 3<>"/dev/tcp/$HOST/10300") 2>/dev/null; then echo "open"; else echo "NOT reachable"; exit 1; fi
