# Projekt: Cohere Transcribe 2 als lokale Spracherkennung (STT) für Home Assistant

## Ziel
Cohere Transcribe 2 (Dezember 2026, Apache 2.0, 14 Sprachen inkl. Deutsch) lokal als
Wyoming-STT-Dienst für die Home-Assistant-Assist-Pipeline betreiben – statt Whisper,
wegen deutlich niedrigerer Fehlerrate auf Deutsch.

## Bisherige Entscheidungen
- Läuft **lokal**, zunächst **nur CPU** (Vulkan/GPU evtl. später).
- Runtime: **CrispASR** (https://github.com/CrispStrobe/CrispASR), C++/ggml, Fork von whisper.cpp.
  - Backend `cohere_v2` wird aus den GGUF-Metadaten erkannt; NICHT `--backend cohere` setzen (das ist das alte 03-2026-Modell).
  - Hat einen **eigenen Wyoming-Server**: `crispasr --server -m model.gguf --port 8080 --wyoming-port 10300`.
    Kein wyoming_openai-Proxy nötig.
  - Meldet die per `-l` gesetzte Sprache (hier `de`) an Home Assistant; TTS wird nur gemeldet, wenn das Modell TTS kann.
  - Weitere nützliche Flags: `--transcript-mode clean`, `--hotwords "A,B,C"`, `-t <threads>`.
  - Für CPU gibt es upstream kein fertiges Image (nur CUDA) → eigener Build per GitHub Actions aus `.devops/main.Dockerfile`.
  - Vulkan-Variante existiert: `.devops/main-vulkan.Dockerfile` und `docker-compose.vulkan.yml` im Repo
    (braucht `/dev/dri` im Container, Gruppen `video`/`render`). `cohere_v2` initialisiert standardmäßig ein GPU-Backend (`crispasr_init_gpu_backend`); Vulkan-Performance dort ist upstream ungemessen (nur CUDA/Metal gemessen).
- Modelle (Q8_0-GGUF auf Hugging Face):
  - Nano (450M, ~482 MB): `cstr/cohere-transcribe-2.0-nano-GGUF` / `cohere-transcribe-2-nano-q8_0.gguf` (Standard)
  - 2B (~2,2 GB): `cstr/cohere-transcribe-2.0-GGUF` / `cohere-transcribe-2-q8_0.gguf`
  - Dateinamen gegen die Modellkarten in `hf_readmes/` von CrispASR v0.8.59 geprüft: stimmen (Nano q8_0 = 504 MB, 2B q8_0 = 2,3 GB).
  Direkter HF-Zugriff war in der Sandbox gesperrt, Existenz der Repos auf huggingface.co also nicht live getestet.
- Referenzwerte (4-Kern-CPU, fremder Test): Nano ~22x Echtzeit, 2B ~6,8x Echtzeit, 20-s-Clip in 2,7 s.

## Dateien in diesem Ordner
- `docker-compose.yml`: Dienst `model-download` (lädt GGUF nach ./models) + Dienst `crispasr`
  (fertiges Image von ghcr.io, gebaut per GitHub Actions; Ports 10300 Wyoming, 8080 HTTP-API).
- `.env.example`: (nach `.env` kopieren) Modellwahl, Sprache, Threads, EXTRA_ARGS, UID/GID.

## Start
```
mkdir -p models
docker compose pull && docker compose up -d
docker compose logs -f crispasr
```
Home Assistant: Einstellungen > Geräte & Dienste > Wyoming hinzufügen, Host = IP, Port 10300,
dann in der Sprachassistenten-Pipeline als Spracherkennung wählen.

## Verifiziert (gegen CrispASR v0.8.59)
- Tag v0.8.59 und `.devops/main.Dockerfile` existieren; Runtime-Image enthält curl (Healthcheck ok), `GET /health` existiert.
- `.devops/run-server.sh` liest `CRISPASR_MODEL/LANGUAGE/PORT/EXTRA_ARGS`, `-l` wird gesetzt, `--wyoming-port`,
  `--hotwords`, `--transcript-mode` sind im CLI vorhanden. Container-User ist uid 1000.

## Status (Stand 2026-12-12)
Läuft produktiv auf CPU (Nano-Modell), Erkennung ist schnell genug.
- Erledigt und am echten Server bestätigt: Images aus GitHub Actions gezogen, Stack gestartet (Modell-Download, Wyoming-Anbindung an Home Assistant),
  `hotword-sync` gegen echtes Home Assistant (77 Namen geladen, 79 Hotwords inkl. 6 manueller), `hotwords.generated.txt` geprüft,
  Sprachbefehle mit Gerätenamen getestet und vielversprechend.
- Bewusst offen: Vulkan (iGPU) bleibt ungetestet, weil die CPU ausreicht. Bei Bedarf: Vergleich mit `COHERE_BENCH=1` (siehe Abschnitt Vulkan).
- Optional: Wirkung der Hotwords systematisch messen (mit/ohne `HASS_TOKEN`); bei Fehltreffern `HOTWORDS_MAX` oder `--hotwords-boost` senken.
- Hilfsskript: `scripts/smoke-test.sh test.wav` (Health, HTTP-Transkription, Wyoming-Port).

## Hotwords (umgesetzt)
- `config/hotwords.txt` (ein Begriff pro Zeile, manuell) + optional Namen aus Home Assistant → Dienst `hotword-sync` schreibt
  `config/hotwords.generated.txt`, CrispASR lädt diese per `--hotwords-file` beim Start. Änderung = `docker compose up -d --force-recreate`
  (der Sync läuft bei jedem Stack-Start neu, `docker compose restart crispasr` allein führt ihn NICHT aus).
- Wirkt auch für Wyoming/Home Assistant (der Wyoming-Server nutzt die Start-Parameter). Anders als bei Whisper gibt es keinen Prompt aus HA.
- Greedy-Bias auf Logits (`--hotwords-boost`, Default 2.0); wird bei `--beam-size` ignoriert, also keine Beam-Search nutzen.
- Nur Hotwords aus Datei ODER `--hotwords` (die Datei überschreibt das Flag).

## Vulkan (umgesetzt, bewusst ungetestet)
- `docker compose -f docker-compose.yml -f docker-compose.vulkan.yml pull && ... up -d` (Override: anderes Dockerfile, /dev/dri, Gruppen video/render, Image-Tag `-vulkan`).
- Im Log nach dem Vulkan-Gerät suchen; Fallback auf CPU erzwingen mit `-ng` in EXTRA_ARGS, GPU erzwingen mit Env `COHERE_DEVICE=vulkan`.
- Falls Vulkan langsamer als CPU ist (bei iGPUs möglich): CPU-Variante nutzen. Beides mit `COHERE_BENCH=1` vergleichen.

## Images via GitHub Actions
- `.github/workflows/build-image.yml` baut CPU- und Vulkan-Image aus CrispASR-Tag (Input `crispasr_version`) und pusht nach `ghcr.io/frauhottelmann/crispasr-cohere:<tag>-cpu|-vulkan`. Kein lokaler Build mehr.
- Start: Actions > "Build CrispASR images" > Run workflow. Paket danach auf "public" stellen (oder `docker login ghcr.io`).

## Dependabot
- `.github/dependabot.yml`: wöchentliche Updates für GitHub Actions (gruppiert) und Image-Tags in den Compose-Dateien.
- Nicht abgedeckt: der CrispASR-Tag (`CRISPASR_VERSION`, Workflow-Input) und das Basis-Image `curlimages/curl:latest` ohne feste Version. Neue CrispASR-Releases manuell prüfen und den Workflow mit dem neuen Tag starten.

## Hugging-Face-Token
- Optional `HF_TOKEN` in `.env`; `model-download` sendet ihn als `Authorization: Bearer` (curl entfernt den Header bei Redirect auf fremde Hosts). Ohne Token wird kein Header gesendet.

## Hotword-Sync aus Home Assistant
- `hotword-sync/sync.py` (Image `ghcr.io/frauhottelmann/crispasr-cohere-hotword-sync`, Workflow `build-hotword-sync.yml`): einmaliger Compose-Dienst,
  CrispASR startet erst danach (`service_completed_successfully`). Aktiv, wenn `HASS_URL` und `HASS_TOKEN` (Admin-Token) in `.env` stehen.
- Liest nur: für Assist freigegebene Entitäten (Namen + Aliase), Bereiche, Etagen. Priorität: genutzte Bereiche/Etagen > Namen aus Domains
  light/switch/fan/media_player/climate/scene/todo > leere Bereiche > übrige Entitäten; manuelle Hotwords stehen immer vorn; Limit `HOTWORDS_MAX` (100).
- Logik aus `wyoming-vulkan-whisper` übernommen. Fehlerfall: letzte erfolgreiche Liste (`config/.hotwords.auto.cache`), Stack startet immer.
- Anders als bei Whisper nicht pro Äußerung, sondern nur beim Stack-Start (CrispASR liest die Liste nicht neu). Getestet: Logik (`hotword-sync/test_sync.py`)
  und Websocket-Ablauf gegen einen Fake-HA; nicht gegen echtes Home Assistant. Wirkung auf die Erkennung mit vielen Hotwords ist ungemessen.
