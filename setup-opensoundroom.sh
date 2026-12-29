#!/bin/bash
# First run on a new machine: checks, .env, the secrets. Safe to run again: it changes nothing that
# is there, except what --bind and --published ask for. It downloads no model and starts nothing.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
# shellcheck source=scripts/common.sh
source scripts/common.sh

usage="usage: ./setup-opensoundroom.sh [--published] [--bind ADDRESS] [--sign-in]
  writes .env and the secrets and checks the folders
  --published     run the images from Docker Hub instead of building them from this checkout
  --bind ADDRESS  publish the web page on this IP address of the server, for example its home-network
                  address, so other devices can open it. Without --bind it stays on 127.0.0.1, this
                  server only.
  --sign-in       ask for a household passphrase on the page (scripts/set_passphrase.sh). Without it
                  whoever reaches the address can use the page."

bind=""
sign_in=""
published=""
while (($# > 0)); do
    case "$1" in
        -h | --help)
            echo "$usage"
            exit 0
            ;;
        --bind)
            octet='(25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])'
            [[ "${2:-}" =~ ^$octet(\.$octet){3}$ ]] \
                || die "--bind needs an IP address of this server, such as 127.0.0.1"
            # The page answers only at the address people type, and nobody can type this one.
            [[ "$2" != 0.0.0.0 ]] \
                || die "--bind needs one address of this server, not 0.0.0.0: see 'ip -brief address'"
            bind="$2"
            shift 2
            ;;
        --published)
            published=yes
            shift
            ;;
        --sign-in)
            sign_in=yes
            shift
            ;;
        *) die "unknown option: $1" ;;
    esac
done

[[ "$(id -u)" -ne 0 ]] || die "run this as your own user, not root: the containers read the secrets as you"
require_docker

# Whether Docker can give a container an NVIDIA card: a working driver and the container toolkit.
has_gpu() {
    command -v nvidia-smi > /dev/null 2>&1 \
        && timeout 30 nvidia-smi -L > /dev/null 2>&1 \
        && { command -v nvidia-ctk > /dev/null 2>&1 || command -v nvidia-container-cli > /dev/null 2>&1; }
}

if [[ -f .env ]]; then
    log_info ".env: kept"
else
    cp .env.example .env
    chmod 600 .env
    set_env_value OPENSOUNDROOM_UID "$(id -u)"
    set_env_value OPENSOUNDROOM_GID "$(id -g)"
    if has_gpu; then
        set_env_value COMPOSE_PROFILES gpu
    else
        log_info "no NVIDIA card with the container toolkit: the model workers stay off (COMPOSE_PROFILES)"
    fi
    log_success ".env: written from .env.example"
fi

if [[ -n "$published" ]]; then
    files="$(get_env_value COMPOSE_FILE)"
    runs_published || set_env_value COMPOSE_FILE "${files:-docker-compose.yaml}:compose/published.yaml"
    log_success "the images: from Docker Hub"
fi

if [[ -n "$bind" ]]; then
    set_env_value OPENSOUNDROOM_BIND "$bind"
    set_env_value ORIGIN "http://$bind:5773"
    log_success "the page: http://$bind:5773"
fi

secrets="$(get_env_value OPENSOUNDROOM_SECRETS_DIR)"
OPENSOUNDROOM_SECRETS_DIR="${secrets:-./secrets}" scripts/make_secrets.sh >&2

# The sign-in is offered when the page is opened to other devices and somebody is there to answer.
if [[ -z "$sign_in" && ! -s "${secrets:-./secrets}/page_passphrase_argon2"
    && -n "$bind" && "$bind" != 127.0.0.1 ]]; then
    if [[ -t 0 ]]; then
        read -r -p "Ask for a household passphrase on that page? (y/N) " answer
        [[ ! "$answer" =~ ^[Yy] ]] || sign_in=yes
    fi
    [[ -n "$sign_in" ]] \
        || log_info "the page has no sign-in: anyone who reaches that address can use it (scripts/set_passphrase.sh turns one on)"
fi
[[ -z "$sign_in" ]] || scripts/set_passphrase.sh

outputs="$(get_env_value OPENSOUNDROOM_OUTPUT_DIR)"
if [[ -n "$outputs" ]]; then
    [[ "$outputs" == /* || "$outputs" == ./* ]] \
        || die "OPENSOUNDROOM_OUTPUT_DIR must start with / or ./ (Docker reads any other name as a volume)"
    [[ -d "$outputs" ]] || die "OPENSOUNDROOM_OUTPUT_DIR is not a folder; make it first: mkdir -p '$outputs'"
    [[ -w "$outputs" ]] || die "OPENSOUNDROOM_OUTPUT_DIR is not writable by you: $outputs"
fi

cache="$(get_env_value OPENSOUNDROOM_CACHE_DIR)"
if [[ -n "$cache" ]]; then
    [[ "$cache" == /* || "$cache" == ./* ]] \
        || die "OPENSOUNDROOM_CACHE_DIR must start with / or ./ (Docker reads any other name as a volume)"
    [[ -d "$cache" ]] || die "OPENSOUNDROOM_CACHE_DIR is not a folder; make it first: mkdir -p '$cache'"
    [[ -w "$cache" ]] || die "OPENSOUNDROOM_CACHE_DIR is not writable by you: $cache"
fi

models="$(get_env_value OPENSOUNDROOM_MODELS_DIR)"
models="${models:-./models}"
[[ "$models" == /* || "$models" == ./* ]] \
    || die "OPENSOUNDROOM_MODELS_DIR must start with / or ./ (Docker reads any other name as a volume)"
# Only the default is made here: a store elsewhere that is missing may be a disk that is not mounted.
[[ "$models" != ./models ]] || mkdir -p "$models"
[[ -d "$models" ]] \
    || die "OPENSOUNDROOM_MODELS_DIR is not a folder; mount its disk, or make it: mkdir -p '$models'"
mkdir -p "$models/sound" || die "cannot make the model folder; make it yourself: mkdir -p '$models/sound'"
[[ -w "$models/sound" ]] || die "the model folder is not writable by you: $models/sound"

log_success "ready: ./opensoundroom.sh start"
