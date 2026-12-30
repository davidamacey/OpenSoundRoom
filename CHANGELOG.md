# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `OPENSOUNDROOM_DATA_DIR` keeps the PostgreSQL data in a folder of your choice, for example on a fast disk. Empty: the
  Docker volume, as before.

## [0.1.0] - 2026-12-29

The first public release.

### Added

- The frozen HTTP contract (`contracts/openapi.json`): the suite's job routes under `/v1` and the
  page's routes under `/api`.
- Jobs kept in PostgreSQL (first migration), with idempotency keys, bounded queues, cancel, history
  and outputs; the worker runner that the model engines will plug into.
- Licence acceptances, downloads and settings kept in the database.
- The `worker-io` service: the queue of the jobs that need no card, and the sweep that takes back lost
  jobs.
- The web page: make, history, models and settings.
- A fake API and a fake ACE-Step server to build and test against.
- The web app's shell, whose server keeps the access token and refuses requests from other sites.
- Compose stack, setup and control scripts, documentation site, hooks and CI files.
- `models`, `update`, `backup` and `restore` commands of the control script.
- A model store setting (`OPENSOUNDROOM_MODELS_DIR`), checked by the setup and mounted read-only.
- The model registry with licence texts, the licence and download routes' service, the
  `downloader` service and `scripts/download-models.sh`.
- Compose overlays for the suite's shared network and the sign-in gate (`compose/`).
- `./setup-opensoundroom.sh --bind ADDRESS` publishes the page on a home-network address; the default
  stays `127.0.0.1`.
- The model workers: music by ACE-Step 1.5 XL turbo and sound effects by MOSS-SoundEffect v2.0, each
  in its own image under the Compose profile `gpu`, with no network to the outside. A model is loaded
  on a leased card, kept warm, and ended when idle, cancelled or when the card is wanted.
- GPU sharing with the suite's gpu-lease tool (`compose/gpu-lease.yaml`), or a Redis lock per card.
- Every generated sound is brought to -14 LUFS (`OPENSOUNDROOM_LOUDNESS_LUFS`) with FFmpeg's two-pass
  loudnorm and a -1.5 dBTP true peak limit: loud, never clipped.
- A link to one job, `/history?job=<id>`, and `GET /api/jobs/{job_id}` behind it.
- An output says `schema` (`opensuite.media-output/1`), `kind` and `links`; a job may ask for its own
  loudness (`loudness_lufs`).
- Drafts (`/v1/drafts`): a program prepares a sound, a person edits and approves it at
  `/drafts/<id>` or from History's Drafts tab. Approving needs the page key, `secrets/page_token`,
  which `./opensoundroom.sh start` makes on an existing install. Database migration 0002.
- `OPENSOUNDROOM_CHAT_URL`, for the link from a draft back to its chat.
- The library search (Openverse and Freesound) and its import job, on the Library page too: only
  licences that allow changes, each file with its credit. `worker-io` has its own image with FFmpeg.
- Documentation site: a home page with sounds the app made and recordings of the app, "Your first sound"
  and "Troubleshooting".
- Images on Docker Hub, and `./setup-opensoundroom.sh --published` to run them instead of building.
- A link to the source code in the About dialog, and issue and pull request templates.
- An optional sign-in for the web page: one household passphrase, off by default, set with
  `scripts/set_passphrase.sh` or `./setup-opensoundroom.sh --sign-in`.

### Fixed

- `backup` no longer fails when a sound is finished or deleted while it runs, and leaves unfinished ones out.
- A `restore` that cannot load its backup starts the app again, and one that was interrupted can be repeated.
- `--bind` refuses `0.0.0.0` and impossible addresses, which made a page nobody could open.
- The Library page waits as long as the API does for a slow library, does not mix two searches, and lets a
  failed import be tried again.
- A model download goes on after a moment without the database, and one that stands still is taken up
  again by itself.
- Cancelling a job also stops the measuring of its sounds, which could take minutes for long music.
- The music worker removes ACE-Step's own copies of the tracks; they filled its memory disk until every
  music job failed.
- A prompt, lyrics or library key with the character U+0000 is refused by name instead of a server
  error, and database errors no longer put stored text in a log.
- The API answers 503 with `Retry-After` while the database is away.
- One graphics card that `nvidia-smi` cannot read no longer makes a model worker look stopped.
- A job whose files cannot be written ends at once and says why.
- One malformed search result no longer fails the whole library search.
- Work folders that a killed worker left are removed once their job has ended.

### Security

- The packages of both model workers are raised where the publishers' pins have known vulnerabilities with
  a fix; the few that cannot be raised are listed with a reason in `scripts/release/trivy-allowlist.txt`.
