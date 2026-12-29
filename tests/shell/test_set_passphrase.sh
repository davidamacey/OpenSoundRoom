#!/bin/bash
# scripts/set_passphrase.sh and `setup --sign-in`: what is kept, and what never reaches a command line.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fake_docker "$work/bin"
# The image's command answers with a hash of what it was given, so the test sees that it arrived.
cat >> "$work/bin/docker" << 'FAKE'
if [[ "$*" == *opensoundroom.passphrase* && "$*" == run* ]]; then
    IFS= read -r words
    printf '$argon2id$made-from-%s\n' "${#words}"
fi
FAKE
# The fake's last line must not decide the status of every other call.
printf 'exit 0\n' >> "$work/bin/docker"
project_copy "$work/app"
cd "$work/app"
./setup-opensoundroom.sh > /dev/null 2>&1
kept=secrets/page_passphrase_argon2

# set_to FIRST AGAIN: the exit status.
set_to() {
    : > "$DOCKER_LOG"
    status=0
    said="$(printf '%s\n%s\n' "$1" "$2" | scripts/set_passphrase.sh 2>&1)" || status=$?
}

set_to "a long passphrase" "a long passphrase"
check "the hash is kept, private" "0:600:\$argon2id\$made-from-17" "$status:$(stat -c %a "$kept"):$(< "$kept")"
check "the passphrase is in no command" "" "$(grep 'long passphrase' "$DOCKER_LOG" || true)"
check "nor printed" no "$([[ "$said" == *"long passphrase"* ]] && echo yes || echo no)"
check "the image has no network" yes "$(grep -q '^run .*--network none' "$DOCKER_LOG" && echo yes || echo no)"

set_to "a long passphrase" "another one"
check "two that differ change nothing" "1:\$argon2id\$made-from-17" "$status:$(< "$kept")"

status=0
scripts/set_passphrase.sh --off > /dev/null 2>&1 || status=$?
check "--off empties the file, which compose still needs" "0:0" "$status:$(stat -c %s "$kept")"

status=0
printf '%s\n%s\n' "a long passphrase" "a long passphrase" \
    | ./setup-opensoundroom.sh --sign-in > /dev/null 2>&1 || status=$?
check "setup --sign-in asks for it" "0:\$argon2id\$made-from-17" "$status:$(< "$kept")"
finish
