# syntax=docker/dockerfile:1
# Build context: the repository root (.dockerignore lets in only what is copied here).
# Two images of one build: `runtime` for the API, the migrations and the downloader, and `io` with
# FFmpeg for the worker that imports library files. Neither holds model code or weights.
# Provenance: the shape of OpenPapers' docker/backend/Dockerfile (commit 18bf766).
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS build
WORKDIR /app
COPY backend/requirements/api.lock ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --require-hashes -r api.lock \
    && /opt/venv/bin/pip uninstall -y pip

FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS base
# The upgrade takes the Debian security fixes the pinned base predates. Compose runs the app with the
# group of the secret files' owner (1000 by default), which gets a name. A new volume takes the mode of
# /outputs, so that whichever user compose names can write there.
# hadolint ignore=DL3005
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && groupadd --gid 1000 owner \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser \
    && install -d -m 1777 /outputs
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONPATH=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp

# The app's own files, apart from what installs, so that a change of the code reinstalls nothing.
FROM scratch AS code
COPY LICENSE NOTICE ATTRIBUTION.md /usr/share/doc/opensoundroom/
# `alembic upgrade head` runs from /app, so its ini and revisions come along.
COPY backend/opensoundroom /app/opensoundroom
COPY backend/alembic /app/alembic
COPY backend/alembic.ini /app/
# The model registry and the licence texts it is read with.
COPY configs /app/configs
COPY models/licences /app/models/licences

# worker-io reads the files it fetches from a library with FFmpeg.
FROM base AS io
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY --from=code /app /app
COPY --from=code /usr/share/doc/opensoundroom /usr/share/doc/opensoundroom
USER 10001
ARG VERSION=dev
LABEL org.opencontainers.image.title="opensoundroom-io" \
      org.opencontainers.image.description="OpenSoundRoom library import worker" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"

# Last, so that a build without a target makes it.
FROM base AS runtime
COPY --from=code /app /app
COPY --from=code /usr/share/doc/opensoundroom /usr/share/doc/opensoundroom
USER 10001
ARG VERSION=dev
LABEL org.opencontainers.image.title="opensoundroom-api" \
      org.opencontainers.image.description="OpenSoundRoom API and migrations" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]
CMD ["uvicorn", "--factory", "opensoundroom.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
