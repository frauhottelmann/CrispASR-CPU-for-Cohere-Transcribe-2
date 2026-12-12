#!/usr/bin/env bash
# Legt die Docker-Secret-Dateien an (leer, Modus 600). Vorhandene Dateien bleiben unverändert.
# Danach Token einfügen, ohne sie in die Shell-History zu schreiben, z. B.:
#   read -rs T && printf '%s' "$T" > secrets/hass_token; unset T
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p secrets
for f in hf_token hass_token; do
  [ -e "secrets/$f" ] || : > "secrets/$f"
  chmod 600 "secrets/$f"
done
echo "secrets/ bereit: hf_token, hass_token (leer = Funktion aus)."
echo "Besitzer muss CRISPASR_UID aus .env entsprechen (aktuell: $(id -u))."
