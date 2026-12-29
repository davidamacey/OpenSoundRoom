# syntax=docker/dockerfile:1
# Build context: the repository root (.dockerignore lets in only what is copied here).
# The effects worker: our Celery worker, FFmpeg, and MOSS-SoundEffect v2.0's own pipeline from its
# pinned commit, in an environment of its own (backend/requirements/moss.lock: torch 2.9, CUDA
# 12.8). It holds no weights. The worker runs the pipeline as a child process (engines/moss_runner.py).
FROM ghcr.io/astral-sh/uv:0.9.18@sha256:5713fa8217f92b80223bc83aac7db36ec80a84437dbc0d04bbc659cae030d8c9 AS uv

FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS base
# The upgrade takes the Debian security fixes the pinned base predates. g++ stays: torch.compile
# builds code when the model is first loaded, and the measured setup had a compiler.
# hadolint ignore=DL3005,DL3008
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 g++ \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && groupadd --gid 1000 owner \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser

FROM base AS build
COPY --from=uv /uv /usr/local/bin/uv
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY backend/requirements/moss.lock backend/requirements/api.lock /tmp/
RUN --mount=type=cache,id=opensoundroom-uv,target=/root/.cache/uv \
    uv venv /opt/moss/venv --python /usr/local/bin/python3.12 \
    && VIRTUAL_ENV=/opt/moss/venv uv pip sync --require-hashes \
        --index-strategy unsafe-best-match /tmp/moss.lock \
    && uv venv /opt/venv --python /usr/local/bin/python3.12 \
    && VIRTUAL_ENV=/opt/venv uv pip sync --require-hashes /tmp/api.lock
# A git source at a full commit id is verified by git itself.
ADD https://github.com/OpenMOSS/MOSS-TTS.git#6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0 /opt/moss/src
RUN --mount=type=cache,id=opensoundroom-uv,target=/root/.cache/uv \
    VIRTUAL_ENV=/opt/moss/venv uv pip install --no-deps --no-build-isolation \
        /opt/moss/src/moss_soundeffect_v2 \
    && cp /opt/moss/src/LICENSE /opt/moss/LICENSE

FROM base AS runtime
COPY --from=build /opt/moss/venv /opt/moss/venv
COPY --from=build /opt/moss/LICENSE /opt/moss/LICENSE
COPY --from=build /opt/venv /opt/venv
RUN install -d -m 1777 /outputs /cache
WORKDIR /app
COPY LICENSE NOTICE ATTRIBUTION.md /usr/share/doc/opensoundroom/
COPY backend/opensoundroom ./opensoundroom
COPY configs ./configs
COPY models/licences ./models/licences
# The compile cache is kept in /cache, so only the first start ever compiles.
# LOGNAME: the container's user id is the host's, which has no passwd entry, and torch asks for a
# user name when it is imported.
ENV PATH="/opt/venv/bin:$PATH" PYTHONPATH=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp \
    LOGNAME=opensoundroom \
    TORCHINDUCTOR_CACHE_DIR=/cache/inductor TRITON_CACHE_DIR=/cache/triton \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility HF_HUB_DISABLE_TELEMETRY=1
USER 10001
ARG VERSION=dev
LABEL org.opencontainers.image.title="opensoundroom-worker-effects" \
      org.opencontainers.image.description="OpenSoundRoom effects worker: MOSS-SoundEffect v2.0 (Apache-2.0)" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later AND Apache-2.0"
# Compose checks the Celery worker itself.
HEALTHCHECK NONE
CMD ["celery", "-A", "opensoundroom.workers.app", "worker", "-Q", "gpu.effects", "-n", "worker-effects@%h"]
