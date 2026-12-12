# CrispASR CPU für Cohere Transcribe 2 (Home Assistant, Wyoming)

Lokale Spracherkennung (STT) für die Home-Assistant-Assist-Pipeline mit
[Cohere Transcribe 2](https://huggingface.co/CohereLabs) (Apache 2.0, 14 Sprachen, gute Erkennungsrate auf Deutsch),
ausgeführt von [CrispASR](https://github.com/CrispStrobe/CrispASR). CrispASR bringt einen eigenen
Wyoming-Server mit, ein zusätzlicher Proxy ist nicht nötig. Läuft auf der CPU, optional mit Vulkan (AMD/Intel-GPU).

## Was ist enthalten

| Teil | Zweck |
| --- | --- |
| `docker-compose.yml` | `model-download` (lädt das GGUF-Modell), `hotword-sync` (Hotwords aus Home Assistant), `crispasr` (Wyoming-Server auf Port 10300, HTTP-API auf 8080) |
| `docker-compose.vulkan.yml` | Override für die Vulkan-Variante (GPU) |
| `.github/workflows/` | Baut die Images (CrispASR CPU/Vulkan und `hotword-sync`) und pusht sie nach ghcr.io |
| `hotword-sync/` | Holt Namen aus Home Assistant und schreibt die Hotword-Liste |
| `config/hotwords.txt` | Manuelle Hotwords, ein Begriff pro Zeile |
| `scripts/smoke-test.sh` | Prüft Health, HTTP-Transkription und Wyoming-Port |

## Schnellstart

```sh
cp .env.example .env        # bei Bedarf anpassen
mkdir -p models
docker compose pull
docker compose up -d
docker compose logs -f crispasr
```

Voraussetzung: Die Images müssen existieren und für dich lesbar sein. Sie werden von den GitHub-Actions-Workflows
nach `ghcr.io/frauhottelmann/` gepusht; das Paket muss auf "public" stehen, sonst vorher `docker login ghcr.io`.
Neues CrispASR-Release bauen: *Actions → Build CrispASR images → Run workflow* (Eingabe: Tag, z. B. `v0.8.59`).

In Home Assistant: *Einstellungen → Geräte & Dienste → Integration hinzufügen → Wyoming*, Host = IP des Servers,
Port `10300`. Danach in der Sprachassistenten-Pipeline als Spracherkennung auswählen.

Test per HTTP oder mit dem Skript:

```sh
curl -F model=x -F language=de -F file=@test.wav http://localhost:8080/v1/audio/transcriptions
scripts/smoke-test.sh test.wav
```

## Konfiguration (`.env`)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `HF_REPO`, `MODEL_FILE` | Nano (q8_0) | Modell. Alternativ das 2B-Modell (genauer, etwa 3x langsamer), siehe `.env.example` |
| `HF_TOKEN` | leer | Optional: Hugging-Face-Token für den Download |
| `LANGUAGE` | `de` | Erkennungssprache, wird auch an Home Assistant gemeldet |
| `THREADS` | `4` | CPU-Threads (skaliert mit den physischen Kernen) |
| `EXTRA_ARGS` | leer | Weitere CrispASR-Flags, z. B. `--transcript-mode clean` (entfernt "äh" und Wiederholungen) |
| `HASS_URL`, `HASS_TOKEN` | leer | Aktivieren den Hotword-Sync aus Home Assistant |
| `HOTWORDS_MAX` | `100` | Obergrenze der Hotword-Liste |
| `CRISPASR_VERSION` | `v0.8.59` | Image-Tag |
| `CRISPASR_UID`, `CRISPASR_GID` | `1000` | Besitzer von `./models` und `./config` |

Das Backend wird aus den GGUF-Metadaten erkannt. `--backend cohere` nicht setzen, das ist das ältere Modell.

## Hotwords

Hotwords verbessern die Erkennung von Raum- und Gerätenamen. CrispASR erhöht dabei beim Greedy-Decoding die
Wahrscheinlichkeit der Wortanfänge (`--hotwords-boost`, Standard 2.0). Mit Beam-Search (`--beam-size`) werden sie ignoriert.

- **Manuell:** `config/hotwords.txt`, ein Begriff pro Zeile.
- **Automatisch aus Home Assistant:** Mit `HASS_URL` und `HASS_TOKEN` (Long-lived Token eines **Administrators**)
  liest der Dienst `hotword-sync` beim Start nur lesend die Namen und Aliase der für Assist freigegebenen Entitäten
  sowie Bereiche und Etagen. Priorität: genutzte Bereiche und Etagen, dann Namen aus Licht, Schalter, Ventilator,
  Mediaplayer, Klima, Szene und Todo, dann leere Bereiche, dann übrige Entitäten. Manuelle Einträge stehen immer vorn.
- Ergebnis ist `config/hotwords.generated.txt` (wird nicht eingecheckt); CrispASR lädt sie beim Start.
  Ist Home Assistant nicht erreichbar, wird die letzte erfolgreiche Liste genutzt, der Stack startet in jedem Fall.
- Die Liste wird **nur beim Stack-Start** aktualisiert: `docker compose up -d --force-recreate`
  (`docker compose restart crispasr` führt den Sync nicht aus).
- Ein über `EXTRA_ARGS` gesetztes `--hotwords` wird durch die Datei überschrieben.

Bei Fehltreffern (Namen tauchen auf, wo sie nicht gesagt wurden) `HOTWORDS_MAX` oder `--hotwords-boost` senken,
zum Beispiel `EXTRA_ARGS=--hotwords-boost 1.5`.

## Vulkan (AMD/Intel-GPU)

```sh
docker compose -f docker-compose.yml -f docker-compose.vulkan.yml pull
docker compose -f docker-compose.yml -f docker-compose.vulkan.yml up -d
```

Braucht `/dev/dri` auf dem Host und Mesa-Treiber. Bei `Unable to find group render` die numerischen
`VIDEO_GID`/`RENDER_GID` in `.env` setzen. Bei iGPUs ist Vulkan nicht zwingend schneller als die CPU; die Variante
ist umgesetzt, aber ungetestet. Vergleichen mit `COHERE_BENCH=1`, GPU erzwingen mit `COHERE_DEVICE=vulkan`,
CPU erzwingen mit `-ng` in `EXTRA_ARGS`.

## Geschwindigkeit

Referenzwerte eines fremden Tests auf einer 4-Kern-CPU: Nano etwa 22-fach Echtzeit, 2B etwa 6,8-fach Echtzeit.

## Weiteres

- Sicherheit: `HF_TOKEN` und `HASS_TOKEN` stehen nur in der lokalen `.env` (in `.gitignore`), nie einchecken.
- Dependabot aktualisiert wöchentlich GitHub Actions, Compose-Images und die Python-Abhängigkeit des Sync-Dienstes.
  Der CrispASR-Tag wird nicht automatisch aktualisiert.
- Projektnotizen und Entscheidungen: `CLAUDE.md`.
