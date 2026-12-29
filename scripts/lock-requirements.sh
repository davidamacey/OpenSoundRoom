#!/bin/bash
# Write backend/requirements/*.lock from the *.in files: every package pinned with its hashes.
# Needs uv (https://docs.astral.sh/uv/pip/compile/). Pass --upgrade to move the transitive pins.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../backend/requirements"
for name in api dev; do
    timeout 300 uv pip compile --quiet --universal --python-version 3.12 --generate-hashes \
        --custom-compile-command scripts/lock-requirements.sh "$@" -o "$name.lock" "$name.in"
done
# The models' own environments: Linux and CUDA only, so they are not locked for every platform. Their
# torch comes from its own index.
lock_model() {
    local name="$1" python="$2"
    shift 2
    timeout 900 uv pip compile --quiet --python-version "$python" --python-platform x86_64-manylinux_2_28 \
        --generate-hashes --custom-compile-command scripts/lock-requirements.sh \
        --extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match \
        --emit-index-url --override "$name.overrides" "$@" -o "$name.lock" "$name.in"
}
lock_model ace 3.11 "$@"
lock_model moss 3.12 "$@"
