---
sidebar_position: 4
---

# Troubleshooting

Start with these two:

```bash
./opensoundroom.sh status      # which services run, and whether they are healthy
./opensoundroom.sh logs api    # or web, worker-music, worker-effects, worker-io, downloader
```

## A job stays queued

Its summary says what it waits for.

| Summary | What to do |
| --- | --- |
| Waiting: its worker is not running | On a server with a card, `COMPOSE_PROFILES=gpu` must be in `.env`; then `./opensoundroom.sh start`. |
| Waiting: no card has ... MiB free | Another program, or the other model, has the memory. `nvidia-smi` shows who. The job starts by itself. |
| Loading the model | Normal. The first sound effect ever takes several minutes, see [the model workers](models.md#the-model-workers). |

With one card the two models take turns: the second waits until the first was idle for
`OPENSOUNDROOM_IDLE_S` seconds. A smaller value makes that wait shorter.

## Setup did not switch the card on

The setup sets `COMPOSE_PROFILES=gpu` only when `nvidia-smi` works and the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
is installed, and only when it writes `.env` for the first time. After installing the toolkit, set the
line in `.env` yourself.

## "Open this page at ..."

The page answers only at the address in `ORIGIN`. Open it there, or publish it at the address you want:
`./setup-opensoundroom.sh --bind ADDRESS`, then `./opensoundroom.sh restart`. See
[other devices](../getting-started/install.md#open-it-from-other-devices).

## A model has no Download button

Accept its licence first: **Read the licence** on the Models page. A download that stopped goes on from
where it was when you press **Resume download**.

## The library search is refused

- `source_not_set_up`: the library is switched off, or Freesound has no key yet. See **Settings**.
- Openverse allows 10 searches a day without a registered client; Settings takes its id and secret.

## The passphrase is lost

Set a new one on the server with `scripts/set_passphrase.sh`, then `./opensoundroom.sh restart`. That
ends every session.
