---
sidebar_position: 2
---

# Testing

Every test file belongs to a tier in `scripts/guards/tiers.toml`, and `scripts/wave.sh` runs them.

| Command | Runs |
| --- | --- |
| `.venv/bin/pytest` | unit and contract tests |
| `scripts/wave.sh shell` | the setup and control scripts, with a stand-in for Docker |
| `scripts/wave.sh db` | the migrations, repositories and query plans on a throw-away PostgreSQL |
| `scripts/wave.sh images` | builds the images and scans them |
| `scripts/wave.sh gpu` | real models on a booked card, through the running stack (see `tests/gpu/test_stack.py`) |
| `scripts/wave.sh all` | everything but `gpu` |

## The fakes

**The API**, to build the page or a client without a database, a card or a model:

```bash
PYTHONPATH=backend:tests/fakes .venv/bin/python tests/fakes/fake_api.py
cd frontend && OPENSOUNDROOM_API_TOKEN=fake-token npm run dev
```

It is the real application with made-up services, so its routes, checks and refusals are the real ones.
The word `fail`, `slow` or `full` in a prompt makes the job fail, run until it is cancelled, or meet a
full queue. Files are tones, always WAV.

**ACE-Step's server**, for the worker that will start it as a child process:

```bash
.venv/bin/python tests/fakes/fake_ace_step.py --port 8001 --mode crash
```

The modes are `ok`, `fail`, `hang`, `crash`, `unhealthy` and `short` (a file of half the length).

**MOSS's runner** is stood in for by `tests/fakes/fake_moss_runner.py`, which speaks the same lines on
stdin and stdout, and the card by `tests/fakes/fake_cards.py`. The engine tests run the real engine
classes against them, including a child that ignores SIGTERM and starts a process of its own.
