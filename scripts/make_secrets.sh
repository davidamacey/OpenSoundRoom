#!/bin/bash
# Create the random secrets, one file each, mode 600, in ./secrets (OPENSOUNDROOM_SECRETS_DIR changes
# it). A file that exists is kept and no value is ever printed.
# Provenance: copied from OpenPapers' scripts/make_secrets.sh (commit 18bf766).
#
#   db_password  the PostgreSQL role
#   api_token    what a caller sends as `Authorization: Bearer`; the web page's server sends it too
#   page_token   what the web page's server alone sends to approve a draft
#   hf_token     made empty: paste a Hugging Face token into it for a gated model's download
#   page_passphrase_argon2
#                made empty: no sign-in. scripts/set_passphrase.sh fills it
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
secrets="${OPENSOUNDROOM_SECRETS_DIR:-$root/secrets}"

if [[ "$(id -u)" -eq 0 ]]; then
    echo "make_secrets: run as your own user, not root: the containers read these files as you" >&2
    exit 1
fi

umask 077
mkdir -p "$secrets"
chmod 700 "$secrets"

random_hex() {
    head -c 32 /dev/urandom | od -An -v -tx1 | tr -d ' \n'
}

# Write through a temporary file so that an interrupted run leaves no empty secret behind.
write_secret() {
    local path="$1" value="$2"
    printf '%s\n' "$value" > "$path.new"
    chmod 600 "$path.new"
    mv "$path.new" "$path"
    echo "created ${path#"$root"/}"
}

for name in db_password api_token page_token; do
    if [[ -s "$secrets/$name" ]]; then
        echo "kept    ${secrets#"$root"/}/$name"
    else
        write_secret "$secrets/$name" "$(random_hex)"
    fi
done

# Compose needs the file of every secret a service names.
for name in hf_token page_passphrase_argon2; do
    if [[ ! -e "$secrets/$name" ]]; then
        : > "$secrets/$name"
        echo "created ${secrets#"$root"/}/$name (empty)"
    fi
done
