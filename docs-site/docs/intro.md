---
sidebar_position: 1
---

# OpenSoundRoom

Describe a tune or a sound; a model on your own graphics card makes it. Every file keeps the model,
revision, seed and licence it came from, so you know later what you may do with it.

## Where to go

| You want to | Read |
| --- | --- |
| run it on your server | [Install](getting-started/install.md) |
| make something | [Your first sound](getting-started/first-sound.md) |
| know what each page of the app does | [The web page](using/web-page.md) |
| ask for sounds from your own program | [Jobs](using/jobs.md) and the [API reference](reference/api.md) |
| find out why a job does not start | [Troubleshooting](operations/troubleshooting.md) |
| know who can reach what | [Security](architecture/security.md) |
| change the code | [Contributing](development/contributing.md) |

## The two models

| | Music | Sound effects |
| --- | --- | --- |
| Model | ACE-Step 1.5 XL turbo | MOSS-SoundEffect v2.0 |
| Licence | MIT | Apache-2.0 |
| Length | 10 to 600 seconds | up to 30 seconds |
| Sound | 48 kHz stereo | 48 kHz mono |
| Takes | tempo, key, lyrics, seed | seed |
| Free memory it asks a card for | 16,000 MiB | 18,000 MiB |
| Download | 30.0 GB | 11.2 GB |

The code that runs them is the publishers' own; OpenSoundRoom starts it, gives it a card and stops it. What changed in
each version is in the [changelog](https://github.com/davidamacey/OpenSoundRoom/blob/main/CHANGELOG.md).
