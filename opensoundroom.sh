#!/bin/bash
# OpenSoundRoom management. The command names are the sibling apps' for the same actions.
# Provenance: the shape of OpenCutRoom's opencutroom.sh (commit 2b91104).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
# shellcheck source=scripts/common.sh
source scripts/common.sh

usage() {
    cat << 'END'
Usage: ./opensoundroom.sh COMMAND

  start [--build]   Start the app and wait until it is healthy
  stop              Stop the app (your data is kept)
  restart           Stop, then start
  status            Container list
  logs [service]    Follow the logs
  health            Whether the app can work; exit 1 when it cannot
  models            What the model store holds; with options, scripts/download-models.sh
  update            Rebuild the images of this checkout on fresh bases, or pull them when they are the
                    published ones, then start
  backup            Write backups/<time>/: the database and the generated files (app running)
  restore DIR [--yes]
                    Replace the database with a backup's and put its files back
  help              This text

First run: ./setup-opensoundroom.sh
END
}

require_setup() {
    require_docker
    [[ -f .env ]] || die "no .env here; run ./setup-opensoundroom.sh first"
}

# A newer version may name a secret this install does not have yet. Files that exist are kept.
ensure_secrets() {
    local folder
    folder="$(get_env_value OPENSOUNDROOM_SECRETS_DIR)"
    OPENSOUNDROOM_SECRETS_DIR="${folder:-./secrets}" scripts/make_secrets.sh | sed '/^kept/d'
}

start() {
    ensure_secrets
    local args=(up -d --wait --wait-timeout 300)
    case "${1:-}" in
        "") ;;
        --build) args+=(--build) ;;
        *) die "unknown option for start: $1" ;;
    esac
    if ! docker compose "${args[@]}"; then
        docker compose logs --no-color --tail 30 api web >&2 || true
        die "OpenSoundRoom did not start; the last log lines are above"
    fi
    log_success "OpenSoundRoom: $(get_env_value ORIGIN)"
}

# The API's own check: it asks the database, Redis and the outputs folder.
health() {
    docker compose exec -T api python -c \
        "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=5)" \
        > /dev/null 2>&1 || die "not ready; see ./opensoundroom.sh status and logs"
    log_success "ready"
}

# The store is <models root>/sound/<family>/<variant>/<revision>/; the marker <revision>.sha256 beside a
# folder says that its files were all checked.
models() {
    if (($# > 0)); then
        [[ -x scripts/download-models.sh ]] || die "this version has no model downloader"
        exec scripts/download-models.sh "$@"
    fi
    local root revision state
    root="$(get_env_value OPENSOUNDROOM_MODELS_DIR)"
    root="${root:-./models}/sound"
    [[ -d "$root" ]] || die "no model folder at $root; run ./setup-opensoundroom.sh"
    for revision in "$root"/*/*/*/; do
        [[ -d "$revision" ]] || continue
        revision="${revision%/}"
        state=incomplete
        [[ ! -f "$revision.sha256" ]] || state=usable
        printf '%s %s %s\n' "$(dirname "${revision#"$root"/}")" "${revision##*/}" "$state"
    done
}

update() {
    if runs_published; then
        docker compose pull
    else
        docker compose build --pull
    fi
    start
}

# Secrets and .env are not in a backup: every install makes its own.
backup() {
    local target part
    target="backups/$(date +%Y%m%d_%H%M%S)"
    part="$target.part"
    [[ ! -e "$target" ]] || die "$target exists; try again in a second"
    umask 077
    mkdir -p "$part"
    # \$: the variables are the container's. The database goes first: a file made meanwhile is extra.
    # tar ends with 1 when a file changed or went while it read, which a running app may do; .work holds
    # the sounds that are not finished.
    if ! docker compose exec -T postgres sh -c "pg_dump -Fc -U \"\$POSTGRES_USER\" \"\$POSTGRES_DB\"" \
        > "$part/db.dump" \
        || ! docker compose exec -T api sh -c "tar -C /outputs --exclude=./.work -cf - . || [ \$? -eq 1 ]" \
            > "$part/outputs.tar"; then
        rm -rf "$part"
        die "the backup failed, see above; the app has to be running (./opensoundroom.sh status)"
    fi
    mv "$part" "$target"
    log_success "backup written to $target"
}

# in_postgres SCRIPT: run it in the database's container, which has the role and database names.
in_postgres() {
    docker compose exec -T postgres sh -c "$1"
}

# restore_failed MESSAGE: nothing was replaced, so the app goes on with what it had.
restore_failed() {
    log_info "starting the app again"
    (start) || log_info "it did not start: ./opensoundroom.sh start"
    die "$1; the database is unchanged"
}

restore() {
    local source="${1:-}" consent="${2:-}" answer=""
    [[ -f "$source/db.dump" && -f "$source/outputs.tar" ]] \
        || die "usage: ./opensoundroom.sh restore DIR [--yes], DIR being a folder that 'backup' wrote"
    tar -tf "$source/outputs.tar" > /dev/null || die "$source/outputs.tar is damaged"
    if [[ "$consent" != --yes ]]; then
        [[ -t 0 ]] || die "restore replaces the database: pass --yes to do it without a question"
        read -r -p "Replace this install's database with the one in $source? (y/N) " answer
        [[ "$answer" =~ ^[Yy] ]] || die "cancelled"
    fi

    ensure_secrets
    # Nothing may write while the data changes.
    docker compose down
    docker compose up -d --wait --wait-timeout 300 postgres
    # Into a second database first: a dump that does not load leaves the present one as it was.
    in_postgres "dropdb --if-exists -U \"\$POSTGRES_USER\" opensoundroom_restore
        createdb -U \"\$POSTGRES_USER\" opensoundroom_restore"
    in_postgres "pg_restore --exit-on-error --no-owner -U \"\$POSTGRES_USER\" -d opensoundroom_restore" \
        < "$source/db.dump" || restore_failed "the dump did not load"
    # The folder of a new volume belongs to root: stripping the "./" of every name leaves the folder's
    # own entry out, so tar does not try to change its mode.
    docker compose run --rm --no-deps -T api tar -C /outputs --strip-components=1 -xf - \
        < "$source/outputs.tar" || restore_failed "the files could not be written"
    # --if-exists: a restore that stopped between these two steps can be run again.
    in_postgres "dropdb --if-exists --force -U \"\$POSTGRES_USER\" \"\$POSTGRES_DB\" &&
        psql -v ON_ERROR_STOP=1 -U \"\$POSTGRES_USER\" -d postgres \
            -c \"ALTER DATABASE opensoundroom_restore RENAME TO \\\"\$POSTGRES_DB\\\"\""
    log_success "restored from $source"
    start
}

command="${1:-help}"
shift || true
case "$command" in
    help | -h | --help)
        usage
        exit 0
        ;;
    start | stop | restart | status | logs | health | update | backup | restore) require_setup ;;
    # Reading the store needs no Docker.
    models) [[ -f .env ]] || die "no .env here; run ./setup-opensoundroom.sh first" ;;
    *)
        usage >&2
        die "unknown command: $command"
        ;;
esac
case "$command" in
    start) start "$@" ;;
    stop) docker compose down ;;
    restart)
        docker compose down
        start
        ;;
    status) docker compose ps ;;
    logs) docker compose logs --follow --tail 200 "$@" ;;
    health) health ;;
    models) models "$@" ;;
    update) update ;;
    backup) backup ;;
    restore) restore "$@" ;;
esac
