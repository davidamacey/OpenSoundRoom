# Plan: OpenSoundRoom, local music and sound effects for the suite

The design OpenSoundRoom was built to, written on 2026-12-26 before any code, with what changed since.
Parts about one household's machines and about other repositories were taken out; the section numbers
stayed, because code and pages cite them. Marks: **[R]** recommendation. Outside facts have a source in
§15; "UNVERIFIED" names the step that settles it.

## 1. Bottom line

- **A new app** owns the sound models, the jobs, the files and the licence records. It works alone; other programs ask it over HTTP.
- **Two models first:** ACE-Step 1.5 XL turbo for music (MIT), MOSS-SoundEffect v2.0 for effects (Apache-2.0). Stable Audio 3 Medium is a later option, off until its licence is accepted.
- **We write no inference code.** ACE-Step runs its own REST server; MOSS v2 has only an official Python pipeline and a Gradio demo, so a small worker calls that pipeline.
- **A GPU prototype came first** (§8). It settled memory, speed and offline start.
- **Every generated or imported sound carries its model or source, revision and licence.**
- **Disk:** about 41 GB of weights for the two defaults.

## 2. Decisions

| # | Question | Decision |
| --- | --- | --- |
| D1 | Name | OpenSoundRoom (§3) |
| D2 | First models | ACE-Step 1.5 and MOSS-SoundEffect v2.0, both under open licences |
| D3 | Stable Audio 3 | An option, not built. It is gated: its user accepts Stability's and Google's Gemma terms |
| D5 | Which model is the default | Chosen on licence. A listening test may change it; the contract does not change |
| D6 | Library accounts | Each install enters its own Openverse client and Freesound key; neither is needed to start |
| D7 | Songs with vocals | Lyrics behind an "advanced" switch, instrumental by default. No covers, no imitation of a given recording, no training |
| D8 | Publishing | Releases, images and packages only after a release round and a trademark check of the name |

## 3. Name

Checked 2026-12-26 on GitHub repository search, PyPI, npm, Docker Hub user names and one web search each. This is a check for obvious clashes, not a trademark search.

| Name | Found | View |
| --- | --- | --- |
| **OpenSoundRoom** | no GitHub repo, all three registries free. Nearest: OPENSOUND (registered, headphones and speakers), "Sound Room Studios" (rehearsal rooms) | **[R]** covers music, effects and later foley; reads as OpenCutRoom's sister |
| OpenFoley | no GitHub repo, registries free. PyPI has an unrelated `foley` package that also finds and makes effects | good for effects, wrong for music |
| OpenSoundtrack | no GitHub repo, registries free. SOUNDTRACK is a live mark for business music streaming software | a likely clash |

Identifiers: repo `OpenSoundRoom`, package `opensoundroom`, settings prefix `OPENSOUNDROOM_`, database and user `opensoundroom`, containers `opensoundroom-{web,api,...}`, images later `davidamacey/opensoundroom-*`. Keep the name in one file per language until D1 is answered.

## 4. Shape

```text
 browser ───────────► web :5773 ──► api :5774 ──► PostgreSQL 18, Redis
 Hearth chat tool ─┐                   ▲              │ Celery queues
 OpenCutRoom ──────┴► hearth-gateway ──┘              ├─ gpu.music    worker-music    child: ACE-Step API server
                      /v1/sound/*                     ├─ gpu.effects  worker-effects  child: MOSS pipeline runner
                                                      ├─ gpu.stable   worker-stable   child: vllm-omni serve  (optional)
                                                      ├─ io           worker-io       library import, measuring
                                                      └─ download     downloader      the only writer of the model store
```

- **Python backend** (FastAPI, SQLAlchemy 2, Alembic, Celery, Redis, PostgreSQL 18), **SvelteKit + Svelte 5** page. The models are Python programs with their own pinned environments, and this is what OpenSpeakers, OpenAudio, OpenPapers and OpenSuite use. Rust would add a language and speed up nothing: the time is spent in the model. OpenCutRoom's "no Python" rule is that repo's own.
- **One worker image per model family**, because their pins conflict: ACE-Step uses Python 3.11 and torch 2.10; MOSS v2 pins Python 3.12, torch 2.9 and transformers 4.57.1. Each has a lock of ours (`ace.lock`, `moss.lock`) with the publisher's versions, raised where one has a known vulnerability with a fix.
- **The model server is a child process of the worker**, on loopback, and is stopped when idle. ACE-Step documents no way to unload a model and no way to cancel a job; ending the process does both and returns all its memory.
- **One order for every GPU job:** take the lease, start the child with `CUDA_VISIBLE_DEVICES=<leased UUID>`, wait for its health route, generate, keep it warm for `OPENSOUNDROOM_IDLE_S` (300 by default), stop it, release the lease. A renewal answered "reserved" finishes nothing new and frees the card: the child is ended and the job goes back to its queue.
- **A child is stopped with SIGTERM, a short grace, then SIGKILL to its process group** (the prototype: both model servers ignore SIGTERM in mid-run).
- **Lease sizes** are the registry's `vram_mb`: 16,000 MiB for ACE-Step without its language model, 18,000 MiB for compiled MOSS (measured peaks plus a margin, `01_prototype.md`).
- **The model workers are under the Compose profile `gpu`,** which the setup switches on when it finds a card: a server without one still starts, and CI builds no GPU image.
- **Leases:** the suite's tool (`tools/gpu-lease`) through the overlay `compose/gpu-lease.yaml`. Without that overlay, a Redis lock per card, copied from `open_speakers/backend/app/gpu/lease.py`. Both sit behind one small interface.
- **Workers have no internet.** They sit on an internal network with `HF_HUB_OFFLINE=1` and a read-only model mount. Only `downloader` and `worker-io` may go out.

## 5. Models

Sizes are from the Hugging Face API on 2026-12-26; memory is the publisher's figure. Nothing was run.

| | ACE-Step 1.5 XL turbo | MOSS-SoundEffect v2.0 | Stable Audio 3 Medium (option) |
| --- | --- | --- | --- |
| For | music, instrumental or with lyrics | sound effects, ambience | both |
| Weights licence | MIT | Apache-2.0 | Stability AI Community; gated; also Gemma terms |
| Revision | `d4a0b288b8` plus shared parts `Ace-Step1.5` `19671f406d` | `517659da40` | `d4d3579395` |
| Download | 20.0 GB + 10.1 GB | 11.2 GB | 10.4 GB |
| Memory | 20 GB, or 16 GB with offload | not stated; one user reports 5.5 GB quantised | 5.7 GB peak |
| Length | 10 to 600 s | up to 30 s, 48 kHz | up to 380 s, 44.1 kHz stereo |
| Takes a tempo and key | yes: `bpm` 30 to 300, `key_scale` | no | no |
| Runs through | its own server, tag `v0.1.8` (`dce621408b`): `POST /release_task`, `POST /query_result`, `GET /v1/audio` | `MossSoundEffectPipeline`, MOSS-TTS `6d24d68d3c`; no HTTP server but a Gradio demo | `vllm serve --omni`, `POST /v1/audio/generate`, image `vllm/vllm-omni:v0.35.0rc1` at Hearth's digest |

**Known traps, to test in §8:**

- ACE-Step copies its own `.py` files **into the checkpoint folder** at start (`model_downloader.py`, `_sync_model_code_files`), so a read-only mount fails. Plan: a folder inside the container with links to the weights and writable copies of the small files.
- It also looks for its models at start and tries Hugging Face or ModelScope when it finds none. It must start with no network, or this server is not usable.
- It ships a Dockerfile but no published image was found at the address its compose file names. We build from the pinned commit; its Dockerfile runs as root and copies `uv:latest`, so ours is written to our Docker rules.
- `GET /v1/audio?path=` reads a server path. It stays on loopback inside the worker and is never passed on.
- vLLM-Omni's model list names MOSS-SoundEffect only in the older 8B, 24 kHz family, not v2.

**Considered and not chosen:** ComfyUI has native ACE-Step 1.5 and Stable Audio 3 workflows with cancel and unload, but nothing for MOSS v2, and it would add a workflow format between us and each model. It is the fallback if ACE-Step's own server fails §8. MiniMax Music 3 is a candidate for later. Foley from a silent video has no model with clean terms worldwide (see OpenCutRoom's research), so v1 describes the shot in words.

## 6. Contract

The job contract that OpenAudio also serves, generated from the Pydantic models into `contracts/openapi.json`. Freeze it at the end of phase 1: Hearth and OpenCutRoom build on it.

| Route | What |
| --- | --- |
| `GET /v1/operations` | `music`, `sound_effect`, `library_import`: JSON Schema of the parameters, `ready`, `reason` |
| `POST /v1/jobs` | `{operation, params, wait_s}` and the header `Idempotency-Key`. 202 with `{job_id, status, poll}`; 200 when it ends within `wait_s` (120 at most, awaited without blocking) |
| `GET /v1/jobs/{id}` | state `queued, running, cancelling, succeeded, failed, cancelled`; progress, one-line summary, outputs, error |
| `POST /v1/jobs/{id}/cancel` | a queued job ends at once; a running one ends its child process |
| `GET /v1/outputs/{id}` | the file, with HTTP Range |
| `GET /v1/status` | the model feed in OpenSpeakers' shape, plus `kind: sound`, `licence`, `home_use_only`, `capabilities`, `limits` |
| `GET /v1/library/search` | Openverse and Freesound (§11), cursor paging |
| `/api/*` | what the page needs: history, models, licence acceptance, downloads, settings |

`music`: `prompt` (1 to 2,000 characters), `seconds`, `model?`, `bpm?`, `key?`, `lyrics?`, `instrumental` (true), `seed?`, `count` (1 to 4), `format` (`flac` or `wav`). `sound_effect`: the same without tempo, key and lyrics. **A value the chosen model cannot use is refused with a reason, not dropped.** Limits are per model, from the registry, and shown in `/v1/operations`.

```json
{"asset": "<sha256>", "url": "/v1/outputs/<id>", "media_type": "audio/flac", "bytes": 0,
 "origin": {"type": "generated", "model": "ace-step-1.5-xl-turbo", "revision": "d4a0b288b8...",
            "licence": {"id": "MIT", "url": "...", "home_use_only": false},
            "prompt": "...", "seed": 7, "asked": {"seconds": 30, "bpm": 120}},
 "measured": {"seconds": 30.02, "sample_rate": 48000, "channels": 2, "loudness_lufs": -14.1, "peak_dbtp": -1.0}}
```

A library import has `origin.type: "library"` with source, page, creator, licence with version, and the attribution text.

**Rules:**

- **Long work never runs in a request.** Submitting stores the row, queues it and returns. The queue is bounded per operation; full is 429 with `Retry-After`. No free card is not an error: the job stays queued and says why.
- **Licences.** `configs/models.yaml` is the one registry: id, revision, files with sizes and sha256, licence id, link and saved text, `home_use_only`, limits, defaults, engine, memory. Each output keeps the licence it was made under, so a later registry edit does not rewrite history. We record facts; we do not judge them.
- **Downloads only after acceptance.** `POST /api/models/{id}/download` is refused with 409 `licence_not_accepted` until that licence text (by its sha256) was accepted on the page or with `scripts/download-models.sh --accept <id>`. Acceptance is a row: model, revision, text hash, time. A changed text asks again. Nothing is downloaded at install or start.
- **The downloader** uses `huggingface_hub.snapshot_download` with a pinned revision, checks every sha256, then writes `<revision>.sha256`, the marker that makes a model usable. It resumes, checks free space first, and is the only service that gets the Hugging Face token.
- **Measured, not trusted.** Length, loudness and peak come from FFmpeg on the finished file. The tempo asked for is labelled "asked".
- **Loud and not clipped** . Every generated file is written through FFmpeg's two-pass `loudnorm` to `OPENSOUNDROOM_LOUDNESS_LUFS` (-14) with a -1.5 dBTP true peak limit, and through `alimiter` where loudnorm alone falls short. A file the library import fetches keeps its level.
- **Access.** `/v1` needs a bearer token; setup makes one. The page listens on loopback unless changed and has an optional household passphrase, off by default, like OpenUpscale; behind the home gate it uses the gate overlay.
- **Logs carry no prompts, lyrics or search words.** Prompts are rows the user can delete.

**Tables** (integer keys inside, public UUIDs outside, SQL only in `repositories/`): `jobs`, `outputs`, `licence_acceptances`, `downloads`, `library_items`, `settings`. History pages by keyset `(created_at, id)`. Every query has an index and a plan test; one Alembic head, tested on a fresh database and as a round trip.

## 7. The repo

Start from **OpenPapers** (newest gates: secrets in files, read-only containers, contract and docs checks), take the job surface from **OpenAudio**, the model registry and GPU parts from **OpenSpeakers**, and the separate downloader from **OpenUpscale**. Copied files get a header with source repo and commit.

```text
backend/opensoundroom/   api/  services/  repositories/  db/  schemas/  gpu/  engines/  library/  workers/
backend/alembic/         backend/requirements/*.in + *.lock
configs/models.yaml      models/cards/  models/licences/
docker/                  api, web, postgres, worker-music, worker-effects, worker-stable
compose/                 gpu-lease.yaml  suite.yaml  gate.yaml  stable-audio.yaml
frontend/                SvelteKit 3, Svelte 5, Tailwind 4, the shared kit; pages Make, History, Library, Models, Settings
contracts/openapi.json   frontend/src/lib/api/schema.d.ts is generated from it
tests/                   unit  contract  db  e2e  gpu  shell  fakes (a fake engine server)
docs/design/00_plan.md   docs-site/   scripts/{guards,hooks,release,test}/
setup-opensoundroom.sh   opensoundroom.sh   docker-compose.yaml   .env.example
README, CLAUDE, CHANGELOG, CONTRIBUTING, SECURITY, NOTICE, ATTRIBUTION, LICENSE (AGPL-3.0), VERSION
```

- **Commands** as in the series: `./setup-opensoundroom.sh`, then `./opensoundroom.sh start|stop|restart|logs|status|health|models|update|backup|restore|help`.
- **Hooks** with `repo-bootstrap` (`bootstrap_repo.py --dry-run` first), then OpenPapers' extra ones: contract current, API types, docs reference, svelte-check, knip, hadolint, shellcheck, gitleaks, public-repo scan. Rust hooks are left out.
- **CI:** `ci.yml` (hooks of both stages, unit, contract, database, image build with a Trivy gate), `docs.yml`, `docs-links.yml`; actions pinned by commit. GPU images are not built in CI. The files are written now and run only after D8.
- **Ports,** free on 2026-12-26: web 5773, API 5774 (loopback), test PostgreSQL 5775, test Redis 5776, browser-test web 5777.
- **Images:** multi-stage, digest-pinned, non-root, no weights inside. Licence texts of ACE-Step, MOSS and the Python packages go into `NOTICE` and the image.

## 8. Step 0: the GPU prototype

Purpose: prove the two official paths and get numbers. A spike, so no tests are needed. Only its results are kept, in [`01_prototype.md`](01_prototype.md).

**Steps:**

1. Download, check the hashes, save the licence texts.
2. Build ACE-Step from the pinned commit with our Dockerfile. Start its API with **no network** and a **read-only** weights mount.
3. MOSS v2: run the official Gradio app first (no code of ours), then the pipeline call.
4. After D3: Stable Audio 3 in the vLLM-Omni image.
5. For each model, cold and warm, at 10 and 30 s, and for music also 120 s: load time, time per second of sound, peak memory sampled each second, real against asked length.
6. ACE-Step with and without its language model, instrumental and with lyrics, at 90, 120 and 140 BPM. Measure the tempo with a beat tracker.
7. End the child in mid-run: is all memory back within 10 seconds?
8. Ten fixed prompts (five music, five effects) per model, unnamed files, for D5.

**Go or stop:**

| Result | Then |
| --- | --- |
| ACE-Step does not start offline, or its memory does not come back | ComfyUI's ACE-Step workflow becomes the music engine; change §5 before lane `engine-music` |
| MOSS v2 needs over 11 GB, or its first compile takes minutes each start | A6000 only; keep the compile cache, or set `TORCHDYNAMO_DISABLE=1` as its README says |
| Tempo is often more than 3 % off | `bpm` stays a wish; OpenCutRoom always measures (planned that way) |
| A model is rejected by ear | swap the default; the contract does not change |

## 9. A chat front end

A chat tool prepares a [draft](../../docs-site/docs/using/jobs.md#drafts-prepare-now-approve-on-the-page) and hands the person its page; it does not start a job on its own. A gateway in front of the app may pass the `/v1` paths through unchanged, holding no jobs of its own. That work is in the front end's repository.

## 10. A video editor

OpenCutRoom asks for a sound over `/v1`, places it on a timeline as a change to review, and keeps its model, revision, prompt and licence with the media. Limits come from the status feed, never from constants. That work is in its repository.

## 11. Libraries and beats

**Search lives in the app [R]**, so Hearth, the editor and later apps share it and the keys are stored once.

- **Openverse first:** `GET /v1/audio/` with `license=cc0,pdm,by`, `filter_dead=true` (its default), and `category=music` for music but `source=freesound` for sound effects: the category of Freesound's sounds is empty, so asking for `sound_effect` finds nothing (checked 2026-12-27). It returns creator, licence and a ready `attribution` text. Registered clients get 100 requests a minute and 10,000 a day by its default settings; without registration, 10 searches a day.
- **Then Freesound** with the user's own key: `GET /apiv2/search/` with `filter` on licence, duration and `bpm`. Previews need no sign-in; the original file needs OAuth2, so v1 imports the high-quality preview and says so.
- **Licence filter:** CC0, public domain and CC BY by default. NC and SA stay hidden until switched on, with the reason shown. ND is never offered.
- **Import is a job:** allowed hosts per source, private addresses refused on every redirect (copy the guard in `OpenAudio/backend/app/sound/fetch.py`), size and time limits, the type checked by FFmpeg, attribution stored in the same transaction as the file.
- **Searching sends words out**, so the page and the chat tool say so. There is no automatic search.
- **Epidemic Sound and Artlist** are not built. They need the vendor's written answer; the research is in OpenCutRoom's sound review.

**Beats:** the editor has its own tracker, so this app adds none. It reports the tempo asked for or stated by the source, marked as such. If a second consumer needs measured beats, use the maintained [`beat_this`](https://github.com/CPJKU/beat_this) package in `worker-io`; do not write one.

## 12. Joining other apps

`compose/suite.yaml` joins a shared network, `compose/gate.yaml` puts the page behind a sign-in gate and `compose/gpu-lease.yaml` shares the cards; the base file stays standalone. Later: `GET /open` deep links, and a producer that makes generated sounds searchable elsewhere.

## 13. Lanes and tests

| Part | State |
| --- | --- |
| prototype, scaffold and frozen contract | done |
| jobs, both engines, models and licences, web page, setup and control scripts | done |
| library search and import, drafts, household passphrase | done |
| browser tests (`tests/e2e`, port 5777) | not started |
| Stable Audio 3 (D3) | not started |
| release 0.1.0 | done |
| listening test (D5) | open |

**Red first.** Each test is seen failing before its fix:

| Lane | Tests |
| --- | --- |
| `jobs-api` | the same `Idempotency-Key` gives one job; `wait_s` does not block another request; a full queue is 429 with `Retry-After`; a parameter the model lacks is 422 naming it; cancel of a queued job never starts an engine; history pages without gaps while jobs arrive; a query-plan test per query; a restarted worker does not leave a job "running" |
| `engine-music`, `engine-effects` (on the fake) | the child starts only with a lease; "reserved" stops it and releases; cancel ends the whole process group; a child that never gets healthy fails within its limit; the lease is released after a crash; no free card leaves the job queued with a reason; a wrong-length file is reported by its measured length |
| `models` | no download without acceptance; a changed licence text asks again; a wrong hash is not usable; too little space stops before the first byte; the token is in no log, row or answer; every registry entry has a licence, a saved text and a pinned revision |
| `web` | the Models page cannot start a download before the licence is accepted; a control the model lacks is not drawn; states for empty, waiting, failed and cancelled |
| `library` | ND is never returned; CC BY without attribution is refused; a redirect to a private address is refused; 429 waits as told; nothing is sent before the user searches |
| `ops` | setup twice changes nothing; no secret is printed; a missing model folder stops with the fix; restore into an empty install gives the same history |

**Standards and how they are checked:**

| Standard | Check |
| --- | --- |
| `database.md` | plan tests, fresh and round-trip migration test, layering guard |
| `api.md` | contract-current hook, generated types, a test that submit returns while an engine hangs, review |
| `python.md` | ruff, mypy, bandit, ratchets at commit |
| `svelte.md` | svelte-check, eslint, design-rule scan, vitest |
| `docker.md`, `shell.md`, supply chain | hadolint, shellcheck, shfmt, compose-config test, Trivy, digest pins |
| Test integrity | tier matrix, assertion and skip guards, parity ledger |
| Docs | docs-vs-code and docs-reference hooks; a behaviour change updates its page in the same change |
| Libraries before own code | each lane cites the pages read; the closing Opus review asks for duplicates and reinvented parts |

**The GPU tier** runs on a real card before a release: one music and one effect job, one cancel, one idle unload, one refused lease, one fresh install from nothing; then the page in a browser.

## 14. Disk

| What | Size |
| --- | --- |
| Weights | 41.3 GB: ACE-Step 30.0, MOSS 11.2; Stable Audio 3 would add 10.4 |
| Worker images | about 10 GB each |

- Weights: `<models>/sound/<family>/<variant>/<revision>/` with `<revision>.sha256` beside each.
- Generated files default to a named Docker volume; the setting `OPENSOUNDROOM_OUTPUT_DIR` moves them. A 3-minute stereo track at 48 kHz, 16 bit is 35 MB before FLAC. The app shows the space used and deletes only when asked.

## 15. Sources and what is not verified

Read 2026-12-26.

- ACE-Step: [API](https://github.com/ace-step/ACE-Step-1.5/blob/main/docs/en/API.md), [GPU guide](https://github.com/ace-step/ACE-Step-1.5/blob/main/docs/en/GPU_COMPATIBILITY.md), its `Dockerfile`, `docker-compose.yml` and `acestep/model_downloader.py`, [XL turbo card](https://huggingface.co/ACE-Step/acestep-v15-xl-turbo), [shared parts](https://huggingface.co/ACE-Step/Ace-Step1.5)
- MOSS: [card](https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0), [package, README and demo](https://github.com/OpenMOSS/MOSS-TTS/tree/main/moss_soundeffect_v2)
- vLLM-Omni: [audio generate API](https://docs.vllm.ai/projects/vllm-omni/en/latest/serving/audio_generate_api/), [supported models](https://docs.vllm.ai/projects/vllm-omni/en/latest/models/supported_models/), [Stable Audio 3 recipe](https://github.com/vllm-project/vllm-omni/blob/main/recipes/StabilityAI/Stable-Audio-3-Medium.md)
- [Stable Audio 3 Medium card](https://huggingface.co/stabilityai/stable-audio-3-medium), [ComfyUI changelog](https://docs.comfy.org/changelog) and its repo's audio workflows
- [Openverse API](https://api.openverse.org/v1/) and its rate settings in `WordPress/openverse`, [Freesound API](https://freesound.org/docs/api/resources_apiv2.html)

**Not verified:**

- Memory, speed and sound quality on an RTX A6000: §8.
- ACE-Step with no network and read-only weights; how it is told "instrumental"; its worker image size: §8.
- Openverse's limits for this install (`GET /v1/rate_limit/` tells after registration), and Freesound's numbers.
- A real trademark search for the name: before publishing.
