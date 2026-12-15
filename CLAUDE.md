# Project: Cohere Transcribe 2 as local speech-to-text (STT) for Home Assistant

## Goal
Run Cohere Transcribe 2 (December 2026, Apache 2.0, 14 languages including German) locally as a
Wyoming STT service for the Home Assistant Assist pipeline, instead of Whisper,
because of its much lower error rate on German.

## Decisions so far
- Runs **locally**, **CPU only** for now (Vulkan/GPU possibly later).
- Runtime: **CrispASR** (https://github.com/CrispStrobe/CrispASR), C++/ggml, a whisper.cpp fork.
  - The `cohere_v2` backend is detected from the GGUF metadata; do NOT set `--backend cohere` (that is the old 03-2026 model).
  - It has its **own Wyoming server**: `crispasr --server -m model.gguf --port 8080 --wyoming-port 10300`.
    No wyoming_openai proxy needed.
  - Reports the language set via `-l` (here `de`) to Home Assistant; TTS is only reported if the model supports TTS.
  - Other useful flags: `--transcript-mode clean`, `--hotwords "A,B,C"`, `-t <threads>`.
  - Upstream publishes prebuilt images at `ghcr.io/crispstrobe/crispasr` (CPU `main`, `main-vulkan`, `main-cuda`, ...; amd64 only), built from the same `.devops/*.Dockerfile` files by its `docker.yml` on `v*` tag pushes. Each release also gets immutable tags `main-<commit>` / `main-vulkan-<commit>`; v0.8.59 = commit `c7c452ce549859b03a99a17f300c39f36d64f638`. The moving tag `main` is the latest release. (An earlier version of these notes wrongly said there was no CPU image; we used to build it ourselves.)
  - A Vulkan variant exists: `.devops/main-vulkan.Dockerfile` and `docker-compose.vulkan.yml` in the repo
    (needs `/dev/dri` in the container, groups `video`/`render`). `cohere_v2` initializes a GPU backend by default (`crispasr_init_gpu_backend`); Vulkan performance there is unmeasured upstream (only CUDA/Metal measured).
- Models (Q8_0 GGUF on Hugging Face):
  - Nano (450M, ~482 MB): `cstr/cohere-transcribe-2.0-nano-GGUF` / `cohere-transcribe-2-nano-q8_0.gguf` (default)
  - 2B (~2.2 GB): `cstr/cohere-transcribe-2.0-GGUF` / `cohere-transcribe-2-q8_0.gguf`
  - File names checked against the model cards in `hf_readmes/` of CrispASR v0.8.59: they match (Nano q8_0 = 504 MB, 2B q8_0 = 2.3 GB).
  Direct Hugging Face access was blocked in the sandbox; the download itself works on the real server (stack runs).
- Reference figures (4-core CPU, third-party test): Nano ~22x real time, 2B ~6.8x real time, 20 s clip in 2.7 s.

## Files in this folder
- `docker-compose.yml`: services `model-download` (fetches the GGUF into ./models), `hotword-sync`, and `crispasr`
  (official upstream image from ghcr.io, pinned by `CRISPASR_COMMIT`; ports 10300 Wyoming, 8080 HTTP API).
- `.env.example`: (copy to `.env`) model choice, language, threads, EXTRA_ARGS, UID/GID.
- `README.md`: user-facing documentation (English).

## Start
```
mkdir -p models
docker compose pull && docker compose up -d
docker compose logs -f crispasr
```
Home Assistant: Settings > Devices & services > add Wyoming, host = IP, port 10300,
then select it as speech-to-text in the voice assistant pipeline.

## Verified (against CrispASR v0.8.59)
- Tag v0.8.59 and `.devops/main.Dockerfile` exist; the runtime image contains curl (healthcheck ok), `GET /health` exists.
- `.devops/run-server.sh` reads `CRISPASR_MODEL/LANGUAGE/PORT/EXTRA_ARGS`, `-l` is set, `--wyoming-port`,
  `--hotwords`, `--transcript-mode` exist in the CLI. Container user is uid 1000.

## Status (as of 2026-12-12)
Running in production on CPU (Nano model); recognition is fast enough.
- Done and confirmed on the real server: images pulled from GitHub Actions, stack started (model download, Wyoming connection to Home Assistant),
  `hotword-sync` against real Home Assistant (77 names loaded, 79 hotwords incl. 6 manual), `hotwords.generated.txt` reviewed,
  voice commands with device names tested and promising.
- Deliberately open: Vulkan (iGPU) stays untested because the CPU is sufficient. If needed: compare with `COHERE_BENCH=1` (see the Vulkan section).
- Optional: measure the effect of hotwords systematically (with/without the `hass_token` secret); on false hits lower `HOTWORDS_MAX` or `--hotwords-boost`.
- Helper script: `scripts/smoke-test.sh test.wav` (health, HTTP transcription, Wyoming port).

## Hotwords (implemented)
- `config/hotwords.txt` (one term per line, manual) + optional names from Home Assistant → the `hotword-sync` service writes
  `config/hotwords.generated.txt`, CrispASR loads it via `--hotwords-file` at startup. To refresh: `docker compose up -d --force-recreate`
  (the sync runs on every stack start; `docker compose restart crispasr` alone does NOT run it).
- Also applies to Wyoming/Home Assistant (the Wyoming server uses the startup parameters). Unlike Whisper, there is no prompt from HA.
- Greedy bias on logits (`--hotwords-boost`, default 2.0); ignored with `--beam-size`, so do not use beam search.
- Hotwords come from the file OR `--hotwords` (the file overrides the flag).

## Vulkan (implemented, deliberately untested)
- `docker compose -f docker-compose.yml -f docker-compose.vulkan.yml pull && ... up -d` (override: upstream `main-vulkan-<commit>` image, /dev/dri, groups video/render).
- Look for the Vulkan device in the log; force CPU with `-ng` in EXTRA_ARGS, force GPU with env `COHERE_DEVICE=vulkan`.
- If Vulkan is slower than the CPU (possible on iGPUs): use the CPU variant. Compare both with `COHERE_BENCH=1`.

## Images via GitHub Actions
- Only `hotword-sync` is built here (`build-hotword-sync.yml`). The former `build-image.yml` was removed: CrispASR now runs from the official upstream image (`main-<commit>` / `main-vulkan-<commit>`), which is built from the same Dockerfiles.
- Upgrade CrispASR: set `CRISPASR_COMMIT` in `.env` to the commit of the new release tag (`git ls-remote https://github.com/CrispStrobe/CrispASR 'refs/tags/v*'`; verify the tag exists in the registry). The old self-built tags `ghcr.io/frauhottelmann/crispasr-cohere:v0.8.59-cpu|-vulkan` still exist but are no longer used or updated.
- Not verified: the image contents (user, env) of the upstream image could not be inspected from the sandbox; equivalence rests on identical Dockerfiles. First `docker compose pull` on the real server confirms it.

## Dependabot
- `.github/dependabot.yml`: weekly updates for GitHub Actions (grouped), image tags in the compose files, and the sync service's Dockerfile and pip dependency.
- Not covered: the CrispASR image tag (`CRISPASR_COMMIT`) and the base image `curlimages/curl:latest` without a fixed version. Check new CrispASR releases manually and update `CRISPASR_COMMIT`.

## Secrets (HF token, HA token)
- Both tokens are Docker secrets (file-based, `./secrets/hf_token`, `./secrets/hass_token`, created by `scripts/init-secrets.sh`, mode 600, in `.gitignore`), NOT env vars.
  Empty file = feature off. Files must be readable by `CRISPASR_UID` (non-swarm file secrets keep host owner/mode). Breaking change: `HF_TOKEN`/`HASS_TOKEN` in `.env` are no longer read by compose.
- `model-download` writes `Authorization: Bearer ...` to a header file in /tmp and calls `curl -H @file`, so the token is never in argv; curl drops the header on redirects to other hosts. Without a token no header is sent.
- `hotword-sync` reads the token from `HASS_TOKEN_FILE` (`/run/secrets/hass_token`); the `HASS_TOKEN` env var remains only as a fallback inside the script.

## Hotword sync from Home Assistant
- `hotword-sync/sync.py` (image `ghcr.io/frauhottelmann/crispasr-cohere-hotword-sync`, workflow `build-hotword-sync.yml`): one-shot compose service,
  CrispASR starts only after it (`service_completed_successfully`). Active when `HASS_URL` is set in `.env` and the `hass_token` secret holds an admin token.
- Reads only: entities exposed to Assist (names + aliases), areas, floors. Priority: areas/floors in use > names from domains
  light/switch/fan/media_player/climate/scene/todo > empty areas > other entities; manual hotwords always come first; limit `HOTWORDS_MAX` (100).
- Logic adapted from `wyoming-vulkan-whisper`. On failure: last successful list (`config/.hotwords.auto.cache`); the stack always starts.
- Unlike Whisper, not per utterance but only at stack start (CrispASR does not reload the list). Tested: logic (`hotword-sync/test_sync.py`),
  websocket flow against a fake HA, and against real Home Assistant (77 names loaded). The effect on recognition with many hotwords is not measured systematically.
