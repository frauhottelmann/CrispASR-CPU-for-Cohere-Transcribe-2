# CrispASR CPU for Cohere Transcribe 2 (Home Assistant, Wyoming)

Local speech-to-text (STT) for the Home Assistant Assist pipeline using
[Cohere Transcribe 2](https://huggingface.co/CohereLabs) (Apache 2.0, 14 languages, strong accuracy on German),
run by [CrispASR](https://github.com/CrispStrobe/CrispASR). CrispASR ships its own Wyoming server, so no extra
proxy is needed. Runs on the CPU, optionally with Vulkan (AMD/Intel GPU).

## What's included

| Part | Purpose |
| --- | --- |
| `docker-compose.yml` | `model-download` (fetches the GGUF model), `hotword-sync` (hotwords from Home Assistant), `crispasr` (Wyoming server on port 10300, HTTP API on 8080) |
| `docker-compose.vulkan.yml` | Override for the Vulkan (GPU) variant |
| `.github/workflows/` | Builds the `hotword-sync` image and pushes it to ghcr.io (CrispASR itself uses the official upstream images) |
| `hotword-sync/` | Fetches names from Home Assistant and writes the hotword list |
| `config/hotwords.txt` | Manual hotwords, one term per line |
| `scripts/smoke-test.sh` | Checks health, HTTP transcription and the Wyoming port |
| `scripts/init-secrets.sh` | Creates the Docker secret files in `secrets/` |

## Quick start

```sh
cp .env.example .env        # adjust as needed
scripts/init-secrets.sh     # creates secrets/hf_token and secrets/hass_token (empty = feature off)
mkdir -p models
docker compose pull
docker compose up -d
docker compose logs -f crispasr
```

Images: CrispASR runs from the official upstream image `ghcr.io/crispstrobe/crispasr` (`main-<commit>` for CPU,
`main-vulkan-<commit>` for Vulkan), pinned to the commit of release v0.8.59. Only the small `hotword-sync` image is built here
(`ghcr.io/frauhottelmann/crispasr-cohere-hotword-sync`, workflow `build-hotword-sync.yml`); set that package to "public"
(or run `docker login ghcr.io`) so the server can pull it.
To upgrade CrispASR, set `CRISPASR_COMMIT` in `.env` to the commit of the new release tag.

In Home Assistant: *Settings → Devices & services → Add integration → Wyoming*, host = server IP, port `10300`.
Then select it as the speech-to-text engine in your voice assistant pipeline.

Test via HTTP or with the script:

```sh
curl -F model=x -F language=de -F file=@test.wav http://localhost:8080/v1/audio/transcriptions
scripts/smoke-test.sh test.wav
```

## Configuration (`.env`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `HF_REPO`, `MODEL_FILE` | Nano (q8_0) | Model. Alternatively the 2B model (more accurate, about 3x slower), see `.env.example` |
| `LANGUAGE` | `de` | Recognition language, also reported to Home Assistant |
| `THREADS` | `4` | CPU threads (scales with physical cores) |
| `EXTRA_ARGS` | empty | Extra CrispASR flags, e.g. `--transcript-mode clean` (removes fillers and repetitions) |
| `HASS_URL` | empty | Home Assistant URL; together with the `hass_token` secret it enables the hotword sync |
| `HOTWORDS_MAX` | `100` | Upper limit of the hotword list |
| `CRISPASR_COMMIT` | commit of v0.8.59 | Upstream image tag suffix: `main-<commit>` (CPU) / `main-vulkan-<commit>` |
| `CRISPASR_UID`, `CRISPASR_GID` | `1000` | Owner of `./models` and `./config` |

### Secrets

Tokens are passed as Docker secrets (files under `secrets/`, mounted at `/run/secrets/` in the container), not as
environment variables, so they do not show up in `docker inspect` or the process environment.

| File | Content | Used by |
| --- | --- | --- |
| `secrets/hf_token` | Hugging Face token (type "Read"), only for private/gated repos or higher download limits | `model-download` |
| `secrets/hass_token` | Long-lived access token of a Home Assistant **administrator** | `hotword-sync` |

An empty file switches the feature off. Write a token without leaving it in your shell history:

```sh
read -rs T && printf '%s' "$T" > secrets/hass_token; unset T
```

The files must be readable by `CRISPASR_UID` (file secrets keep the host file's owner and mode). The `model-download`
service hands the token to curl through a short-lived header file, so it never appears in a process list.
`secrets/` is in `.gitignore`.

The backend is detected from the GGUF metadata. Do not set `--backend cohere`; that is the older model.

## Hotwords

Hotwords improve recognition of room and device names. With greedy decoding, CrispASR raises the probability of
the first tokens of each hotword (`--hotwords-boost`, default 2.0). They are ignored with beam search (`--beam-size`).

- **Manual:** `config/hotwords.txt`, one term per line.
- **Automatic from Home Assistant:** With `HASS_URL` and the `hass_token` secret (long-lived token of an **administrator**),
  the `hotword-sync` service reads, read-only and at startup, the names and aliases of entities exposed to Assist,
  plus areas and floors. Priority: areas and floors in use, then names from light, switch, fan, media player,
  climate, scene and todo, then empty areas, then remaining entities. Manual entries always come first.
- The result is `config/hotwords.generated.txt` (not committed); CrispASR loads it at startup.
  If Home Assistant is unreachable, the last successful list is used and the stack starts regardless.
- The list is refreshed **only at stack start**: `docker compose up -d --force-recreate`
  (`docker compose restart crispasr` does not run the sync).
- A `--hotwords` flag set via `EXTRA_ARGS` is overridden by the file.

If names show up where they were not spoken, lower `HOTWORDS_MAX` or `--hotwords-boost`,
for example `EXTRA_ARGS=--hotwords-boost 1.5`.

## Vulkan (AMD/Intel GPU)

```sh
docker compose -f docker-compose.yml -f docker-compose.vulkan.yml pull
docker compose -f docker-compose.yml -f docker-compose.vulkan.yml up -d
```

Needs `/dev/dri` on the host and Mesa drivers. On `Unable to find group render`, set the numeric
`VIDEO_GID`/`RENDER_GID` in `.env`. On iGPUs Vulkan is not necessarily faster than the CPU; this variant is
implemented but untested. Compare with `COHERE_BENCH=1`, force the GPU with `COHERE_DEVICE=vulkan`,
force the CPU with `-ng` in `EXTRA_ARGS`.

## Performance

Reference figures from a third-party test on a 4-core CPU: Nano about 22x real time, 2B about 6.8x real time.

## Notes

- Security: tokens live only in `secrets/` (in `.gitignore`); never commit them.
- Dependabot updates GitHub Actions, compose images and the sync service's Python dependency weekly.
  The CrispASR tag is not updated automatically.
- Project notes and decisions: `CLAUDE.md`.

## Credits

Hotword selection logic adapted from `wyoming-vulkan-whisper` (MIT, Copyright (c) 2025 Michael Hansen); see `NOTICE`.
This project is licensed under the MIT License (see `LICENSE`).
