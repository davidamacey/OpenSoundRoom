#!/bin/bash
# Turn the web page's sign-in on or off: one passphrase for the household. Only its argon2 hash is
# kept, in secrets/page_passphrase_argon2.
# Provenance: OpenUpscale's scripts/set_passphrase.sh.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=scripts/common.sh
source scripts/common.sh

image=opensoundroom-api:dev
apply="To apply it: ./opensoundroom.sh restart"

[[ -f .env ]] || die "no .env here; run ./setup-opensoundroom.sh first"
folder="$(get_env_value OPENSOUNDROOM_SECRETS_DIR)"
target="${folder:-./secrets}/page_passphrase_argon2"

# keep VALUE: write it through a temporary file, private.
keep() {
    umask 077
    mkdir -p "$(dirname "$target")"
    printf '%s' "$1" > "$target.new"
    mv "$target.new" "$target"
}

case "${1:-}" in
    --off)
        keep ""
        log_success "sign-in is off. $apply"
        exit 0
        ;;
    "") ;;
    *) die "usage: scripts/set_passphrase.sh [--off]" ;;
esac

require_docker
IFS= read -rs -p "New household passphrase (at least 10 characters): " first || true
echo >&2
IFS= read -rs -p "Again: " second || true
echo >&2
[[ "$first" == "$second" ]] || die "the two did not match; nothing was changed"

docker image inspect "$image" > /dev/null 2>&1 || docker compose build api >&2
# On standard input, never as an argument, which other users could read.
hash="$(printf '%s\n' "$first" | docker run --rm -i --network none --read-only --cap-drop ALL \
    "$image" python -m opensoundroom.passphrase)" \
    || die "nothing was changed; an image of an older version needs ./opensoundroom.sh update first"
[[ "$hash" == \$argon2* ]] || die "the image gave no hash; nothing was changed"
keep "$hash"
log_success "sign-in is on. $apply"
