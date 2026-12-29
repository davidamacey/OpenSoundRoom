# shellcheck shell=bash
# Assertions of the shell tests, a stand-in for `docker` that records its arguments, and a copy of the
# project so that no test touches the checkout.
# Provenance: adapted from OpenCutRoom's tests/shell/lib.sh (commit 2b91104).

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FAILURES=0

check() {
    local name="$1" expected="$2" actual="$3"
    if [[ "$expected" == "$actual" ]]; then
        echo "ok   $name"
    else
        echo "FAIL $name: expected [$expected] got [$actual]"
        FAILURES=$((FAILURES + 1))
    fi
}

# fake_docker DIR: a `docker` first on PATH that appends its arguments to $DOCKER_LOG. It fails for the
# command line in $DOCKER_FAIL.
fake_docker() {
    mkdir -p "$1"
    cat > "$1/docker" << 'FAKE'
#!/bin/bash
echo "$*" >> "$DOCKER_LOG"
[[ -z "${DOCKER_FAIL:-}" || "$*" != "$DOCKER_FAIL"* ]]
FAKE
    chmod +x "$1/docker"
    export PATH="$1:$PATH" DOCKER_LOG="$1/log"
    : > "$DOCKER_LOG"
}

# project_copy DIR: what a clone has, as far as the scripts look.
project_copy() {
    mkdir -p "$1/scripts"
    cp "$ROOT/opensoundroom.sh" "$ROOT/setup-opensoundroom.sh" "$ROOT/.env.example" "$1/"
    cp "$ROOT/scripts/common.sh" "$ROOT/scripts/make_secrets.sh" "$1/scripts/"
    cp "$ROOT/scripts/set_passphrase.sh" "$1/scripts/"
}

finish() {
    if ((FAILURES > 0)); then
        echo "$FAILURES check(s) failed"
        exit 1
    fi
}
