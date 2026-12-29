---
sidebar_position: 2
---

# The model store

`OPENSOUNDROOM_MODELS_DIR` in `.env` is the models root, `./models` unless you change it. This app's
models are under its `sound/` folder, so the root can be a store that other apps use too:

```text
<models root>/sound/<family>/<variant>/<revision>/          the files of one pinned revision
<models root>/sound/<family>/<variant>/<revision>.sha256    written when every file was checked
```

The setup makes `./models`. Any other folder must exist before the setup runs: a missing one may be a
disk that is not mounted. The containers see the `sound/` folder as `/models`, read-only in all of them
but the downloader.

`./opensoundroom.sh models` lists what the store holds and whether each revision is `usable` (it has
its checksum file) or `incomplete`.

## Getting a model

No model is downloaded at install or start, and none before its licence was accepted:

```bash
scripts/download-models.sh                 # the models and their state
scripts/download-models.sh --accept ID     # show the licence, accept it, download
```

A gated model also needs your Hugging Face token in `secrets/hf_token`.

The app has to be running. The `downloader` service fetches one model at a time, checks every file
against its SHA-256 and only then writes the checksum file that makes the model usable. A stopped or
cancelled download goes on from where it was when you start it again. One that was interrupted, by a
restart for example, is taken up again by itself within about 15 minutes. A model that is already in the
store counts as installed, whether or not its licence was accepted here; accepting is what allows a
download.

## The model workers

With `COMPOSE_PROFILES=gpu`, two services make the sounds:

| Service | Model | Asks a card for | What it runs |
| --- | --- | --- | --- |
| `worker-music` | ACE-Step 1.5 XL turbo | 16,000 MiB | ACE-Step's own API server, without its language model |
| `worker-effects` | MOSS-SoundEffect v2.0 | 18,000 MiB | MOSS's own pipeline, compiled |

Each starts its model when a job comes and a card has the room, keeps it for `OPENSOUNDROOM_IDLE_S`
seconds (300) and then ends the process, which gives all the memory back. A cancelled job ends the
process too: neither model can stop a job in mid-run. While no card is free, a job stays `queued` and
its summary says why. The workers have no network to the outside and only read the model store.

The first time the effects model starts, it compiles itself, which takes several minutes. The result is
kept in the volume `opensoundroom_cache` (or `OPENSOUNDROOM_CACHE_DIR`), so later starts take under a
minute. Sound effects are mono; music is stereo.

Every generated sound is brought to `OPENSOUNDROOM_LOUDNESS_LUFS` (-14) with FFmpeg's two-pass
[loudnorm](https://ffmpeg.org/ffmpeg-filters.html#loudnorm), with its true peak limited to -1.5 dBTP,
so it is loud and never clipped. Where the loudness can be reached without passing that limit the whole
sound is scaled. A sparse sound with sharp peaks (a creak, a knock) cannot be: its peaks are limited
with FFmpeg's [alimiter](https://ffmpeg.org/ffmpeg-filters.html#alimiter), and it can end a few LU under
the target. A silent sound, or one too short to measure, keeps its level.

## Sharing the cards

`OPENSOUNDROOM_GPUS` keeps the workers to some cards, numbered as `nvidia-smi` numbers them. By
default each worker takes a lock on a card in Redis, so the two models never share one. On a server
with one card, the second model then waits until the first has been idle.

With the suite's [gpu-lease tool](suite.md#sharing-the-graphics-cards) the workers instead ask it for
memory, so both models can be on one large card and other apps' models are counted.
