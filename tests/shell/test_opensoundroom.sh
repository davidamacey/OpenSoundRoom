#!/bin/bash
# opensoundroom.sh: which docker commands each command runs.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fake_docker "$work/bin"
project_copy "$work/app"
cd "$work/app"

# run ARGS...: the exit status; the compose commands it ran are in $ran, one per line.
run() {
    : > "$DOCKER_LOG"
    status=0
    ./opensoundroom.sh "$@" > /dev/null 2>&1 || status=$?
    ran="$(grep '^compose' "$DOCKER_LOG" | grep -v '^compose version' || true)"
}

run start
check "start without .env is refused" "1:" "$status:$ran"
cp .env.example .env
run start --build
check "start --build" "0:compose up -d --wait --wait-timeout 300 --build" "$status:$ran"
run start --fast
check "an unknown option is refused" "1:" "$status:$ran"
run stop
check "stop keeps the volumes" "0:compose down" "$status:$ran"
run logs api
check "logs of one service" "0:compose logs --follow --tail 200 api" "$status:$ran"
run update
check "update rebuilds from fresh bases, then starts" \
    "0:compose build --pull"$'\n'"compose up -d --wait --wait-timeout 300" "$status:$ran"
echo "COMPOSE_FILE=docker-compose.yaml:compose/published.yaml" >> .env
run update
check "update pulls the published images" \
    "0:compose pull"$'\n'"compose up -d --wait --wait-timeout 300" "$status:$ran"
sed -i '/^COMPOSE_FILE=/d' .env

store=models/sound/ace-step-1.5/xl-turbo
mkdir -p "$store/abc123" "$store/def456"
touch "$store/abc123.sha256"
listed="$(./opensoundroom.sh models 2> /dev/null || true)"
check "models lists what is usable" \
    "ace-step-1.5/xl-turbo abc123 usable"$'\n'"ace-step-1.5/xl-turbo def456 incomplete" "$listed"
run models --accept some-model
check "a download needs the downloader" "1:" "$status:$ran"
printf '#!/bin/bash\necho "$*" > "$DOCKER_LOG.download"\n' > scripts/download-models.sh
chmod +x scripts/download-models.sh
run models --accept some-model
check "options go to the downloader" "0:--accept some-model" "$status:$(< "$DOCKER_LOG.download")"

rm -rf secrets
run start
check "start makes a secret that a newer version added" "0:600" \
    "$status:$(stat -c %a secrets/page_token 2> /dev/null || true)"

run nonsense
check "an unknown command is refused" "1:" "$status:$ran"
export DOCKER_FAIL="compose exec"
run health
check "health fails when the app is not ready" 1 "$status"
finish
