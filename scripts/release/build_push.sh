#!/bin/bash
# Build the six images, pass each through the Trivy gate and push them to Docker Hub. Nothing is
# pushed unless every image passes. See docs-site/docs/development/releasing.md.
# Provenance: the shape of OpenPapers' scripts/release/build_push.sh.
#
# usage: scripts/release/build_push.sh [--no-push | --push-only]
#   --no-push    build and scan only
#   --push-only  push what an earlier --no-push of this same commit built and scanned
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."

repository=davidamacey
version="$(< VERSION)"
commit="$(git rev-parse HEAD)"
build=true
push=true
case "${1:-}" in
    "") ;;
    --no-push) push=false ;;
    --push-only) build=false ;;
    *)
        echo "usage: scripts/release/build_push.sh [--no-push | --push-only]" >&2
        exit 2
        ;;
esac
[[ -z "$(git status --porcelain)" ]] || {
    echo "uncommitted changes: an image must be what its commit says" >&2
    exit 1
}

# name:Dockerfile:target:build context
entries=(
    postgres:docker/postgres/Dockerfile::docker/postgres
    api:docker/api/Dockerfile:runtime:.
    io:docker/api/Dockerfile:io:.
    web:frontend/Dockerfile::frontend
    worker-music:docker/worker-music/Dockerfile::.
    worker-effects:docker/worker-effects/Dockerfile::.
)
failed=()
for entry in "${entries[@]}"; do
    IFS=: read -r name dockerfile target context <<< "$entry"
    image="$repository/opensoundroom-$name:$version"
    if [[ "$build" == true ]]; then
        echo "== build $image"
        # amd64 only: the model workers need an NVIDIA card and CUDA wheels.
        timeout 5400 docker build --platform linux/amd64 --build-arg "VERSION=$version" \
            --label "org.opencontainers.image.revision=$commit" \
            --label org.opencontainers.image.source=https://github.com/davidamacey/OpenSoundRoom \
            ${target:+--target "$target"} --tag "$image" --file "$dockerfile" "$context"
        # Other scans on the host do not wait for this one's cache lock. Trivy's own limit of five minutes
        # is too short for the 10 GB of a model worker.
        TRIVY_CACHE_BACKEND="${TRIVY_CACHE_BACKEND:-memory}" TRIVY_TIMEOUT="${TRIVY_TIMEOUT:-30m}" \
            timeout 2000 scripts/release/trivy_gate.sh image "$image" || failed+=("$name")
    fi
    [[ "$(docker inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")" == "$commit" ]] || {
        echo "$image was not built from $commit" >&2
        exit 1
    }
done
if [[ ${#failed[@]} -gt 0 ]]; then
    echo "the scan failed: ${failed[*]}; nothing is pushed" >&2
    exit 1
fi
[[ "$push" == true ]] || {
    echo "built and scanned: $version"
    exit 0
}
for entry in "${entries[@]}"; do
    image="$repository/opensoundroom-${entry%%:*}"
    docker tag "$image:$version" "$image:latest"
    timeout 7200 docker push "$image:$version"
    timeout 600 docker push "$image:latest"
done
echo "pushed: $version"
