# syntax=docker/dockerfile:1
# The official PostgreSQL 18 image with a gosu built by a current Go and the Debian security fixes
# its base predates, so that it passes the Trivy gate.
# Provenance: the gosu stage and the upgrade step are OpenPapers' docker/postgres/Dockerfile
# (commit 18bf766), without its extensions.
# No USER line: the entrypoint starts as root to own the data folder and then drops to postgres.
ARG BASE=postgres:18-trixie@sha256:6ffe8a1f493d046f17c6ba72238347d9b9c63bf90d1dd385ecee394942eaf8bc

FROM golang:1.26-alpine@sha256:4d2cf55d41880773be5cf6ad35fbdd53d3555d44e476a7892594482eac973bbe AS gosu
ENV CGO_ENABLED=0 GOTOOLCHAIN=local
WORKDIR /src
SHELL ["/bin/ash", "-o", "pipefail", "-c"]
ADD --checksum=sha256:207a2045e890d3ca3326027c5f585733085960b401a49dbc00e3bb628c054cf8 \
    https://github.com/tianon/gosu/archive/refs/tags/1.20.tar.gz /tmp/gosu.tar.gz
RUN tar -xzf /tmp/gosu.tar.gz --strip-components=1 \
    && go build -trimpath -ldflags '-d -w' -buildvcs=false -o /out/gosu . \
    && /out/gosu nobody true

FROM ${BASE}
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
# Packages of the PostgreSQL apt repository are held: the pinned server version stays.
RUN dpkg-query -W -f='${Package} ${Version}\n' | awk '$2 ~ /pgdg/ {print $1}' | xargs -r apt-mark hold \
    && apt-mark showhold | grep -qx postgresql-18 \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
COPY --from=gosu /out/gosu /usr/local/bin/gosu
ARG VERSION=dev
LABEL org.opencontainers.image.title="opensoundroom-postgres" \
      org.opencontainers.image.description="PostgreSQL 18 for OpenSoundRoom" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"
