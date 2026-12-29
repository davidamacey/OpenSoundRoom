# syntax=docker/dockerfile:1
# Build context: the repository root (.dockerignore lets in only what is copied here).
# The music worker: our Celery worker, FFmpeg, and ACE-Step 1.5's own API server from its pinned
# commit (tag v0.1.8), in an environment of its own (backend/requirements/ace.lock: Python 3.11, torch
# 2.10, CUDA 12.8). It holds no weights. The worker runs in a
# Python 3.12 environment of its own and starts the server as a child process.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS base
# The upgrade takes the Debian security fixes the pinned base predates.
# hadolint ignore=DL3005,DL3008
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && groupadd --gid 1000 owner \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser

FROM base AS build
COPY --from=uv /uv /usr/local/bin/uv
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc g++ libc6-dev \
    && rm -rf /var/lib/apt/lists/*
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=copy
# A git source at a full commit id is verified by git itself.
ADD https://github.com/ace-step/ACE-Step-1.5.git#dce621408bee8c31b4fcf4811682eb9359e1bc94 /opt/ace
WORKDIR /opt/ace
COPY backend/requirements/ace.lock backend/requirements/api.lock /tmp/
# ACE-Step runs from its source folder, as its own uv sync installs it. Removed: the pip and setuptools of
# the bare Python and gradio's page server for Node, which nothing here runs.
RUN --mount=type=cache,id=opensoundroom-uv,target=/root/.cache/uv \
    uv python install 3.11 \
    && uv venv /opt/ace/.venv --python 3.11 \
    && VIRTUAL_ENV=/opt/ace/.venv uv pip sync --require-hashes \
        --index-strategy unsafe-best-match /tmp/ace.lock \
    && VIRTUAL_ENV=/opt/ace/.venv uv pip install --no-deps --no-build-isolation \
        /opt/ace/acestep/third_parts/nano-vllm --editable /opt/ace \
    && rm -r /opt/python/cpython-3.11*/lib/python3.11/site-packages/* \
        /opt/ace/.venv/lib/python3.11/site-packages/gradio/templates/node \
    && uv venv /opt/venv --python /usr/local/bin/python3.12 \
    && VIRTUAL_ENV=/opt/venv uv pip sync --require-hashes /tmp/api.lock

FROM base AS runtime
COPY --from=build /opt/python /opt/python
COPY --from=build /opt/ace /opt/ace
COPY --from=build /opt/venv /opt/venv
# The server writes to these three; compose mounts memory over them (the root is read-only).
RUN install -d -m 1777 /opt/ace/checkpoints /opt/ace/.cache /opt/ace/gradio_outputs /outputs
WORKDIR /app
COPY LICENSE NOTICE ATTRIBUTION.md /usr/share/doc/opensoundroom/
COPY backend/opensoundroom ./opensoundroom
COPY configs ./configs
COPY models/licences ./models/licences
# LOGNAME: the container's user id is the host's, which has no passwd entry, and torch asks for a
# user name when it is imported.
ENV PATH="/opt/venv/bin:$PATH" PYTHONPATH=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp \
    LOGNAME=opensoundroom \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility HF_HUB_DISABLE_TELEMETRY=1 GRADIO_ANALYTICS_ENABLED=False
USER 10001
ARG VERSION=dev
LABEL org.opencontainers.image.title="opensoundroom-worker-music" \
      org.opencontainers.image.description="OpenSoundRoom music worker: ACE-Step 1.5 (MIT)" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later AND MIT"
# Compose checks the Celery worker itself.
HEALTHCHECK NONE
CMD ["celery", "-A", "opensoundroom.workers.app", "worker", "-Q", "gpu.music", "-n", "worker-music@%h"]
