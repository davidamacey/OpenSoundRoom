#!/bin/bash
# The test wave on a merged tree. Every step is bounded; run one step per background job, or `all`.
# Provenance: the shape of OpenPapers' scripts/wave.sh (commit 18bf766).
#
#   scripts/wave.sh hooks    every hook on all files, commit and push stages
#   scripts/wave.sh unit     unit, contract and web tests
#   scripts/wave.sh shell    the setup and control scripts
#   scripts/wave.sh db       database tests and query plans
#   scripts/wave.sh images   build the images and pass them through the Trivy gate
#   scripts/wave.sh gpu      real models on a booked card against the running stack (server only; book
#                            the card first; the variables are in tests/gpu/test_stack.py)
#   scripts/wave.sh all      every step but `gpu`; a failed step does not stop the others
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

# `shell-tests` is left to the shell step, which runs the same tests.
step_hooks() {
    timeout 1800 .venv/bin/pre-commit run --all-files --show-diff-on-failure
    SKIP=shell-tests timeout 1800 .venv/bin/pre-commit run --all-files --hook-stage pre-push \
        --show-diff-on-failure
}

step_unit() {
    timeout 900 .venv/bin/pytest tests/unit tests/contract -v
    (cd frontend && timeout 600 npm test)
}

step_shell() {
    timeout 300 scripts/shell_tests.sh
}

# In a subshell: its variables and its trap end with it.
step_db() (
    trap 'scripts/db_stack.sh down' EXIT
    scripts/db_stack.sh up > /dev/null
    eval "$(scripts/db_stack.sh env)"
    timeout 1800 .venv/bin/pytest tests/db -v -m db
)

step_images() {
    local image status=0
    timeout 3600 docker compose --env-file /dev/null build
    # Other projects scan on this host too: an in-memory scan cache does not wait for their lock.
    export TRIVY_CACHE_BACKEND="${TRIVY_CACHE_BACKEND:-memory}"
    for image in opensoundroom-api:dev opensoundroom-io:dev opensoundroom-web:dev \
        opensoundroom-postgres:dev; do
        echo "== $image"
        timeout 900 scripts/release/trivy_gate.sh image "$image" || status=1
    done
    return "$status"
}

step_gpu() {
    timeout 7200 .venv/bin/pytest tests/gpu -v -m gpu
}

case "${1:-}" in
    hooks | unit | shell | db | images | gpu)
        "step_$1"
        ;;
    all)
        failed=()
        for name in hooks unit shell db images; do
            echo "=== wave: $name"
            # A child process, so that `set -e` still stops a step at its first failure.
            "$root/scripts/wave.sh" "$name" || failed+=("$name")
        done
        if [[ ${#failed[@]} -gt 0 ]]; then
            echo "wave: failed: ${failed[*]}" >&2
            exit 1
        fi
        echo "wave: every step passed"
        ;;
    *)
        echo "usage: scripts/wave.sh hooks|unit|shell|db|images|gpu|all" >&2
        exit 2
        ;;
esac
