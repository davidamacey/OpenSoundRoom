---
sidebar_position: 1
---

# Configuration reference

This page is generated from the settings class and `.env.example` by `scripts/docs_reference.py`. Do not edit it.

Non-secret settings go in `.env` next to `docker-compose.yaml`. An empty value means the
default. Secrets are files, listed at the end.

## Web page

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENSOUNDROOM_BIND` | `127.0.0.1` | text | Address the web page listens on. 127.0.0.1 is only this server. No sign-in until you set one. |
| `ORIGIN` | `http://127.0.0.1:5773` | text | The address people type to open the page, with scheme and port. A change sent from any other origin is refused, so change it together with OPENSOUNDROOM_BIND. |
| `OPENSOUNDROOM_CHAT_URL` | empty | text | The chat's public address (for example Open WebUI's), for the link from a draft back to its chat. Empty: no link. |
| `OPENSOUNDROOM_LOG_LEVEL` | `INFO` | `DEBUG` or `INFO` or `WARNING` or `ERROR` | Log level: DEBUG, INFO, WARNING or ERROR. |
| `SUITE_NETWORK` | empty | text | The shared network of compose/suite.yaml, which COMPOSE_FILE adds: COMPOSE_FILE=docker-compose.yaml:compose/suite.yaml (or compose/gate.yaml, or both). Read only there. |
| `OPENSOUNDROOM_VERSION` | empty | text | Which published images to run, with compose/published.yaml (./setup-opensoundroom.sh --published): empty for the version of this checkout. Read only there. |

## Folders and users

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENSOUNDROOM_OUTPUT_DIR` | empty | path | Host folder for the generated and imported files; it must exist and be writable by OPENSOUNDROOM_UID. Empty: the Docker volume opensoundroom_outputs. In the containers it is /outputs. |
| `OPENSOUNDROOM_MODELS_DIR` | `./models` | path | Host folder of the model store (&#60;models root&#62;). This app's weights are under its sound/ folder, as &#60;family&#62;/&#60;variant&#62;/&#60;revision&#62;/, and the containers see that folder as /models. The setup makes ./models; any other folder must exist. |
| `OPENSOUNDROOM_SECRETS_DIR` | `./secrets` | text | Host folder with the secret files, mounted read-only. |
| `OPENSOUNDROOM_DATA_DIR` | empty | text | Host folder for the PostgreSQL data, for example on a fast disk. Empty: the Docker volume opensoundroom_pgdata. Choose before the first start; a later change starts an empty database unless you copy the data first. |
| `OPENSOUNDROOM_UID` | `1000` | whole number | User and group the containers run as: the owner of the secret files (`id -u`, `id -g`). |
| `OPENSOUNDROOM_GID` | `1000` | whole number | User and group the containers run as: the owner of the secret files (`id -u`, `id -g`). |

## Models on a graphics card

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `COMPOSE_PROFILES` | empty | text | `gpu` starts the model workers; empty leaves them out, so jobs for a model stay queued. The setup writes `gpu` when this server has an NVIDIA card and the container toolkit. |
| `OPENSOUNDROOM_GPUS` | empty | text | The cards the model workers may use, as `nvidia-smi` numbers them, for example `0` or `0,2`. Empty: every card. A job takes the fitting card with the most free memory. |
| `OPENSOUNDROOM_IDLE_S` | `300` | number | Seconds a model stays loaded on its card after its last job. |
| `OPENSOUNDROOM_LOUDNESS_LUFS` | `-14` | number | The loudness every generated sound is brought to, in LUFS (integrated, EBU R 128), from -30 to -9. -14 is what streaming players play at; -23 is the broadcast standard. |
| `OPENSOUNDROOM_CACHE_DIR` | empty | text | Host folder for the compiled effects model; it must exist and be writable by OPENSOUNDROOM_UID. Empty: the Docker volume opensoundroom_cache. |
| `GPU_LEASE_TOOL_DIR` | empty | text | Only with compose/gpu-lease.yaml, which shares the cards with the suite's other apps: the folder of its gpu-lease tool and of the tool's state. COMPOSE_FILE=docker-compose.yaml:compose/gpu-lease.yaml |
| `GPU_LEASE_STATE_DIR` | empty | text | Only with compose/gpu-lease.yaml, which shares the cards with the suite's other apps: the folder of its gpu-lease tool and of the tool's state. COMPOSE_FILE=docker-compose.yaml:compose/gpu-lease.yaml |

## Database and Redis

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENSOUNDROOM_DB_HOST` | `opensoundroom-postgres` | text | Postgres host name. |
| `OPENSOUNDROOM_DB_PORT` | `5432` | whole number | Postgres port. |
| `OPENSOUNDROOM_DB_NAME` | `opensoundroom` | text | Database name. |
| `OPENSOUNDROOM_DB_USER` | `opensoundroom` | text | Database role. |
| `OPENSOUNDROOM_DB_POOL_SIZE` | `10` | whole number | Connections each process keeps open; a request that finds none free waits. |
| `OPENSOUNDROOM_DB_POOL_TIMEOUT_S` | `2` | number | Seconds a request waits for a connection before it is answered as busy. |
| `OPENSOUNDROOM_DB_STATEMENT_TIMEOUT_MS` | `2000` | whole number | Milliseconds after which a query of a request is stopped. |
| `OPENSOUNDROOM_REDIS_URL` | `redis://opensoundroom-redis:6379/0` | text | Redis address: the job queue. |

## Secret files

Each is a file `secrets/<name>`, read by the containers as `/run/secrets/<name>`. Outside
Docker, set the variable of the same name (`OPENSOUNDROOM_<NAME>`).

| File | Made by | What it is |
| --- | --- | --- |
| `db_password` | `scripts/make_secrets.sh` | Password of the Postgres role. |
| `hf_token` | `scripts/make_secrets.sh`, empty | Your Hugging Face token, pasted in by you. Only for a gated model's download. |
| `api_token` | `scripts/make_secrets.sh` | What a caller sends as `Authorization: Bearer`. |
| `page_passphrase_argon2` | `scripts/set_passphrase.sh`, empty without | The argon2 hash of the passphrase the web page asks for. Empty: no sign-in. |
| `page_token` | `scripts/make_secrets.sh` | What the web page's server sends to approve a draft. No other program needs it. |
