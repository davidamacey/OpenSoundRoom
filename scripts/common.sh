# shellcheck shell=bash
# Shared functions of opensoundroom.sh and setup-opensoundroom.sh. Source it; it only defines things.
# Provenance: the parts of OpenCutRoom's scripts/common.sh these two use (commit 2b91104).
#
# .env is never sourced: it is data, read and written one KEY=VALUE line at a time.

# Messages go to stderr, so a function's stdout is only its result.
log_info() { printf '[INFO] %s\n' "$1" >&2; }
log_success() { printf '[OK] %s\n' "$1" >&2; }
log_error() { printf '[ERROR] %s\n' "$1" >&2; }

die() {
    log_error "$1"
    exit 1
}

# get_env_value KEY [FILE]: the value of the last KEY= line, without a quote pair around it.
get_env_value() {
    local key="$1" file="${2:-.env}" value
    [[ -f "$file" ]] || return 0
    value="$(sed -n "s/^${key}=//p" "$file" | tail -n 1)"
    if [[ "$value" =~ ^\"(.*)\"$ || "$value" =~ ^\'(.*)\'$ ]]; then
        value="${BASH_REMATCH[1]}"
    fi
    printf '%s\n' "$value"
}

# set_env_value KEY VALUE [FILE]: replace the KEY= line or append one. The value is written literally.
set_env_value() {
    local key="$1" value="$2" file="${3:-.env}" tmp
    [[ "$value" != *$'\n'* ]] || die "$key: a value cannot span lines"
    touch "$file"
    tmp="$(mktemp "${file}.XXXXXX")"
    # ENVIRON, not -v: awk -v would interpret backslashes in the value.
    KEY="$key" VALUE="$value" awk -F= '
        $1 == ENVIRON["KEY"] { if (!done) print ENVIRON["KEY"] "=" ENVIRON["VALUE"]; done = 1; next }
        { print }
        END { if (!done) print ENVIRON["KEY"] "=" ENVIRON["VALUE"] }
    ' "$file" > "$tmp"
    chmod 600 "$tmp"
    mv "$tmp" "$file"
}

# Whether this install takes its images from Docker Hub.
runs_published() {
    [[ "$(get_env_value COMPOSE_FILE)" == *compose/published.yaml* ]]
}

require_docker() {
    command -v docker > /dev/null 2>&1 || die "docker is not installed: https://docs.docker.com/get-docker/"
    docker info > /dev/null 2>&1 || die "the Docker daemon is not reachable by your user"
    docker compose version > /dev/null 2>&1 || die "the 'docker compose' plugin is not installed"
}
