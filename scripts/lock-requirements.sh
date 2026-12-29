#!/bin/bash
# Write backend/requirements/*.lock from the *.in files: every package pinned with its hashes.
# Needs uv (https://docs.astral.sh/uv/pip/compile/). Pass --upgrade to move the transitive pins.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../backend/requirements"
for name in api dev; do
    timeout 300 uv pip compile --quiet --universal --python-version 3.12 --generate-hashes \
        --custom-compile-command scripts/lock-requirements.sh "$@" -o "$name.lock" "$name.in"
done
# The effects model's own environment: Linux and CUDA only, so it is not locked for every platform.
# The worker's Python there is the image's; torch comes from its own index.
timeout 900 uv pip compile --quiet --python-version 3.12 --python-platform x86_64-manylinux_2_28 \
    --generate-hashes --custom-compile-command scripts/lock-requirements.sh \
    --extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match \
    --emit-index-url "$@" -o moss.lock moss.in
