# Third-party notices

Python and npm dependencies keep their own licences; they are pinned in
`backend/requirements/*.lock`, `frontend/package-lock.json` and `docs-site/package-lock.json`.

## Fonts and icons

The web app bundles Inter and JetBrains Mono, the documentation site Schibsted Grotesk (all OFL-1.1), and
the app's icons are from [Lucide](https://lucide.dev) (ISC).

## Sounds of the documentation site

`docs-site/static/audio/` was made by this app: the door and the rain with MOSS-SoundEffect v2.0
(Apache-2.0), the beat with ACE-Step 1.5 XL turbo (MIT). Prompts, revisions and seeds are in
`docs-site/src/home/sounds.json`.

## Models

No image and no file of this repository holds model weights. The model worker images hold the
publishers' code at a pinned commit, built by `docker/worker-music` and `docker/worker-effects`:

| Image | Code | Commit | Licence | In the image |
| --- | --- | --- | --- | --- |
| `opensoundroom-worker-music` | [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5), tag v0.1.8 | `dce621408b` | MIT | `/opt/ace/LICENSE` |
| `opensoundroom-worker-effects` | [MOSS-TTS](https://github.com/OpenMOSS/MOSS-TTS), folder `moss_soundeffect_v2` | `6d24d68d3c` | Apache-2.0 | `/opt/moss/LICENSE` |

Their Python packages keep their own licences (ACE-Step's `uv.lock` at that commit;
`backend/requirements/moss.lock`), and the FFmpeg of Debian that both images and `opensoundroom-io` (the
import worker) hold is GPL-2.0-or-later.

## Libraries

The search asks [Openverse](https://api.openverse.org/v1/) and
[Freesound](https://freesound.org/docs/api/). Every imported file keeps its creator, licence and credit
line; use them as its licence asks.

## ACE-Step's wire

`tests/fakes/fake_ace_step.py` answers like the HTTP API of
[ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) (MIT) at tag v0.1.8. It holds none of its
code.
