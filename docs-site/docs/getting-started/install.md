---
sidebar_position: 1
---

# Install

You need Linux with Docker and its Compose plugin. To generate sound you also need an NVIDIA card with
about 16 to 18 GB free and the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
Without them the app runs and the [library search](../using/web-page.md#library) works, but nothing
is generated. Keep about 60 GB of disk free for both models and their images.

```bash
git clone https://github.com/davidamacey/OpenSoundRoom.git
cd OpenSoundRoom
./setup-opensoundroom.sh --published     # writes .env and the secrets; safe to run again
./opensoundroom.sh start
```

On a server with a card the setup writes `COMPOSE_PROFILES=gpu` to `.env`, which starts the
[model workers](../operations/models.md#the-model-workers). Their images are large (about 10 GB each),
so the first start takes a while.

`--published` runs the images on [Docker Hub](https://hub.docker.com/r/davidamacey/opensoundroom-api) that
belong to this checkout's version. Without it, `./opensoundroom.sh start --build` builds them from the
checkout.

Open `http://127.0.0.1:5773` and [make your first sound](first-sound.md). `./opensoundroom.sh help` lists the commands.

To update, [back up](../operations/backup-restore.md), run `git pull` and then `./opensoundroom.sh update`,
which pulls the published images, or rebuilds your own on fresh base images, and starts them.

The setup downloads no model and starts nothing. It makes the [model store](../operations/models.md)
folder and five files in `secrets/`, readable only by you:
the database password, the [access token](../architecture/security.md#the-access-token), the
[page key](../architecture/security.md#approving-a-draft), and two that start empty, for a Hugging Face
token and the household passphrase.

## Open it from other devices

The page listens on this server only until you say otherwise. To publish it on the server's
home-network address:

```bash
./setup-opensoundroom.sh --bind 192.0.2.10   # your server's address
./opensoundroom.sh restart
```

That writes `OPENSOUNDROOM_BIND` and `ORIGIN` to `.env`. The page then answers only at
`http://192.0.2.10:5773`, not at `127.0.0.1` or another name of the server.

**The page has no sign-in unless you set one.** Without it, whoever reaches that address can make and
delete sounds, accept model licences, start model downloads and change the settings. With `--bind` on a
terminal the setup offers a household passphrase; at any time:

```bash
scripts/set_passphrase.sh        # or: ./setup-opensoundroom.sh --sign-in
./opensoundroom.sh restart
```

`scripts/set_passphrase.sh --off` removes it. Behind the
[sign-in gate](../operations/suite.md#the-sign-in-gate) the gate signs people in instead.
`--bind 127.0.0.1` takes the publishing back.

## Settings

Edit `.env`, then run `./opensoundroom.sh restart`. All settings are in the
[configuration reference](../reference/configuration.md). The ones you may want first:

- `OPENSOUNDROOM_MODELS_DIR`: the [model store](../operations/models.md), for example on a large disk.
- `OPENSOUNDROOM_GPUS` and `OPENSOUNDROOM_IDLE_S`: which cards are used and how long a model stays on one.
- `OPENSOUNDROOM_OUTPUT_DIR`: a folder for the sounds, instead of a Docker volume. Make it first.
- `OPENSOUNDROOM_BIND` and `ORIGIN`: where the page listens and the address you type. Change them
  together, and read the [security page](../architecture/security.md) first.
