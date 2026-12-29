---
sidebar_position: 3
---

# With the suite

The base `docker-compose.yaml` stands alone. Two optional files in `compose/` join it to other apps.
Name them in `.env`, then run `./opensoundroom.sh restart`:

```bash
COMPOSE_FILE=docker-compose.yaml:compose/suite.yaml
```

## The shared network

`compose/suite.yaml` puts the API and the page on the network named by `SUITE_NETWORK`, which must
exist. Other apps on it reach them as `http://opensoundroom-api:8000` (with the
[access token](../architecture/security.md#the-access-token)) and
`http://opensoundroom-web:3000/healthz`.

## OpenSuite's home page

OpenSuite's Open button goes to port 5773 of the address you typed into OpenSuite. Publish the page on
that same address (`./setup-opensoundroom.sh --bind ADDRESS`, see
[install](../getting-started/install.md#open-it-from-other-devices)). Its health check goes to the
server itself by default, which a page bound to one address does not answer: add the shared network
above and give OpenSuite's `opensoundroom` entry, in its own `config/apps.yaml`,
`health_url: http://opensoundroom-web:3000/healthz`.

## The sign-in gate

`compose/gate.yaml` puts the page on the network `gate_opensoundroom`, which the household's sign-in gate
makes (`scripts/gate.sh add-app opensoundroom` in the gate's own repository). Set `ORIGIN` to the
address the gate serves and keep `OPENSOUNDROOM_BIND` on `127.0.0.1`.

Both files together:

```bash
COMPOSE_FILE=docker-compose.yaml:compose/suite.yaml:compose/gate.yaml
```

## Sharing the graphics cards

`compose/gpu-lease.yaml` makes the model workers use the suite's `gpu-lease` tool (the folder
`tools/gpu-lease` of the suite repository). Before a model is loaded its worker asks the tool for a
card with that much memory free; while another app has reserved the card, the worker ends its model
and the job waits. In `.env`:

```bash
COMPOSE_FILE=docker-compose.yaml:compose/gpu-lease.yaml
GPU_LEASE_TOOL_DIR=/path/to/open-suite/tools/gpu-lease
GPU_LEASE_STATE_DIR=/path/to/open-suite/state
```

Run the tool's `gpu_lease.py init` on the host once. The workers need to write the state folder, which
they do as `OPENSOUNDROOM_UID`.
