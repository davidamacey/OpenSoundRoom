#!/bin/bash
# backup and restore: what one install writes, an empty one reads back. The stand-in for docker keeps a
# "database" in files and runs the archive commands on a folder that stands for /outputs.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

shopt -s nullglob
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin"
cat > "$work/bin/docker" << 'FAKE'
#!/bin/bash
# $STATE/db/<name> is a database, $STATE/outputs the folder of the outputs.
echo "$*" >> "$STATE/log"
[[ -z "${DOCKER_FAIL:-}" || "$*" != *"$DOCKER_FAIL"* ]] || exit 1
case "$*" in
    *"pg_dump "*) cat "$STATE/db/opensoundroom" ;;
    *"pg_restore "*) cat > "$STATE/db/opensoundroom_restore" ;;
    *'ALTER DATABASE'*) mv "$STATE/db/opensoundroom_restore" "$STATE/db/opensoundroom" ;;
    *"tar -C /outputs "*"-cf -"*)
        # The real script on the stand-in folder; TAR_STATUS is what tar says at the end.
        tar() { command tar "$@"; return "${TAR_STATUS:-0}"; }
        export -f tar
        last="${*: -1:1}"
        bash -c "${last//\/outputs/$STATE/outputs}" 2> /dev/null < /dev/null
        ;;
    *"tar -C /outputs "*"-xf -"*) tar -C "$STATE/outputs" --strip-components=1 -xf - ;;
esac
FAKE
chmod +x "$work/bin/docker"
export PATH="$work/bin:$PATH"

# install NAME HISTORY: a set-up copy whose database holds HISTORY.
install() {
    project_copy "$work/$1"
    cp "$work/$1/.env.example" "$work/$1/.env"
    mkdir -p "$work/$1-state/db" "$work/$1-state/outputs"
    printf '%s' "$2" > "$work/$1-state/db/opensoundroom"
}

# in_install NAME ARGS...: the exit status is in $status.
in_install() {
    local name="$1"
    shift
    export STATE="$work/$name-state"
    : > "$STATE/log"
    status=0
    changed=""
    (cd "$work/$name" && ./opensoundroom.sh "$@") > /dev/null 2>&1 < /dev/null || status=$?
    changed="$(grep -E '^compose (down|up|run|exec)' "$STATE/log" || true)"
}

install old "job 1, job 2"
printf 'tone' > "$work/old-state/outputs/one.flac"
in_install old backup
check "backup succeeds" 0 "$status"
made=("$work"/old/backups/*)
check "one backup folder" 1 "${#made[@]}"
check "it is private" 700 "$(stat -c %a "${made[0]}" 2> /dev/null || true)"

mkdir -p "$work/old-state/outputs/.work/job"
printf 'half' > "$work/old-state/outputs/.work/job/two.wav"
sleep 1
TAR_STATUS=1 in_install old backup
check "a file that changes meanwhile does not fail the backup" 0 "$status"
made=("$work"/old/backups/*)
check "a sound that is being made is left out" "" "$(tar -tf "${made[-1]}/outputs.tar" | grep '\.work' || true)"
sleep 1
TAR_STATUS=2 in_install old backup
check "a real tar error does" 1 "$status"

install new ""
in_install new restore "${made[0]}"
check "restore without consent is refused" 1 "$status"
check "and touches nothing" "" "$changed"
in_install new restore "$work/nothing" --yes
check "a folder that is no backup is refused" "1:" "$status:$changed"
DOCKER_FAIL="pg_restore " in_install new restore "${made[0]}" --yes
check "a failed restore keeps the database" "1:" "$status:$(cat "$STATE/db/opensoundroom")"
check "and never drops it" "" "$(grep -E 'dropdb .*--force' "$STATE/log" || true)"
check "and the app is started again" yes "$(grep -q '^compose up' <<< "$(tail -n 5 "$STATE/log")" && echo yes || echo no)"
rm "$STATE/db/opensoundroom"
in_install new restore "${made[0]}" --yes
check "restore succeeds, also after one that stopped half way" "0:1" \
    "$status:$(grep -c 'dropdb --if-exists --force' "$STATE/log" || true)"
# The folder of a new volume belongs to root: extracting the archive's "./" would try to change its
# mode and fail. The stand-in owns its folder and cannot show that, so the command is checked.
check "the outputs folder itself is left alone" 1 \
    "$(grep -c 'tar -C /outputs --strip-components=1 -xf -' "$STATE/log" || true)"
check "the history is the same" "job 1, job 2" "$(cat "$STATE/db/opensoundroom")"
check "the files are the same" "tone" "$(cat "$STATE/outputs/one.flac" 2> /dev/null || true)"

DOCKER_FAIL="tar -C /outputs " in_install old backup
check "a failed backup fails" 1 "$status"
left=("$work"/old/backups/*)
check "and leaves nothing half written" 2 "${#left[@]}"
finish
