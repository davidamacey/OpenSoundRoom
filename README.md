<p align="center">
  <img src="docs-site/static/img/logo.svg" width="72" alt="">
</p>

<h1 align="center">OpenSoundRoom</h1>

<p align="center">
  Describe a sound. Get the file, with the model, seed and licence it came from.<br>
  Music and sound effects, made on your own graphics card.
</p>

<p align="center">
  <a href="https://davidamacey.github.io/OpenSoundRoom/">Documentation</a> ·
  <a href="docs-site/docs/getting-started/install.md">Install</a> ·
  <a href="docs-site/docs/getting-started/first-sound.md">Your first sound</a> ·
  <a href="docs-site/docs/reference/api.md">API</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![A sound effect and a piece of music are described, made and played on the Make page](docs-site/static/img/make-a-sound.gif)

*Recorded in the running app; the wait for the graphics card is shortened.*

## What it does

- **Makes music and effects from words.** ACE-Step 1.5 XL turbo makes music, with a tempo, key and
  lyrics if you like. MOSS-SoundEffect v2.0 makes sound effects. Both run on your server, in containers
  with no route to the internet.
- **Remembers where every file came from:** model, revision, seed, prompt, and the licence as it was that
  day.
- **Asks before it downloads.** No model is fetched at install or start, and none before you accepted its
  licence.
- **Finds recordings too.** Search Openverse and Freesound and import a sound with its credit line.
- **Shares the card.** A model is loaded when a job needs it and ended when it is idle.
- **Has an API.** Other programs send jobs, follow them and fetch files; a chat tool can prepare a draft
  that a person approves on the page.

## Start

You need Linux with Docker and Compose. To make sounds you also need an NVIDIA card with 16 GB (music) or
18 GB (effects) of free memory and the NVIDIA Container Toolkit. Both models take about 41 GB of disk.

```bash
git clone https://github.com/davidamacey/OpenSoundRoom.git
cd OpenSoundRoom
./setup-opensoundroom.sh --published     # writes .env and the secrets; downloads no model
./opensoundroom.sh start
```

That runs the [images on Docker Hub](https://hub.docker.com/r/davidamacey/opensoundroom-api); leave out
`--published` and use `start --build` to build them from the checkout. Then open `http://127.0.0.1:5773`, accept a model's licence, download it, and
[make your first sound](docs-site/docs/getting-started/first-sound.md). The page listens on this server
only and has no sign-in until you set one: read
[opening it to other devices](docs-site/docs/getting-started/install.md#open-it-from-other-devices) first.

`./opensoundroom.sh help` lists the commands, among them `backup`, `restore` and `update`.

## Develop

[Contributing](docs-site/docs/development/contributing.md) has the set-up and the checks. The page on a
fake API, with no Docker, database or model:

```bash
PYTHONPATH=backend:tests/fakes .venv/bin/python tests/fakes/fake_api.py
cd frontend && OPENSOUNDROOM_API_TOKEN=fake-token npm run dev
```

Python (FastAPI, Celery, PostgreSQL) behind a SvelteKit page. How the parts talk is in the
[architecture overview](docs-site/docs/architecture/overview.md); report security problems as
[`SECURITY.md`](SECURITY.md) says.

## Licence

AGPL-3.0-or-later ([`LICENSE`](LICENSE)). The models have their own licences, which the app shows before a
download. Notices are in [`NOTICE`](NOTICE) and [`ATTRIBUTION.md`](ATTRIBUTION.md).
