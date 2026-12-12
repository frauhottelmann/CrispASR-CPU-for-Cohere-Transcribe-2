#!/usr/bin/env bash
# Smoke-Test nach `docker compose up -d`: Health, HTTP-Transkription, Wyoming-Port.
# Nutzung: scripts/smoke-test.sh [audio.wav] [host]
set -euo pipefail
WAV="${1:-}"; HOST="${2:-localhost}"

echo "1) Health ..."
curl -fsS "http://$HOST:8080/health" && echo

if [ -n "$WAV" ]; then
  echo "2) Transkription von $WAV ..."
  time curl -fsS -F model=x -F language=de -F "file=@$WAV" "http://$HOST:8080/v1/audio/transcriptions"
  echo
else
  echo "2) Übersprungen (keine WAV-Datei angegeben: scripts/smoke-test.sh test.wav)"
fi

echo "3) Wyoming-Port 10300 ..."
if (exec 3<>"/dev/tcp/$HOST/10300") 2>/dev/null; then echo "offen"; else echo "NICHT erreichbar"; exit 1; fi
