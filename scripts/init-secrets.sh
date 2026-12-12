#!/usr/bin/env bash
# Creates the Docker secret files (empty, mode 600). Existing files are left unchanged.
# Then add the tokens without writing them to the shell history, e.g.:
#   read -rs T && printf '%s' "$T" > secrets/hass_token; unset T
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p secrets
for f in hf_token hass_token; do
  [ -e "secrets/$f" ] || : > "secrets/$f"
  chmod 600 "secrets/$f"
done
echo "secrets/ ready: hf_token, hass_token (empty = feature off)."
echo "The owner must match CRISPASR_UID from .env (current user: $(id -u))."
