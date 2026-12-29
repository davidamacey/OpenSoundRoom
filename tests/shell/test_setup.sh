#!/bin/bash
# setup-opensoundroom.sh: what it writes, that a second run changes nothing, and what it refuses.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fake_docker "$work/bin"
# A card, as the setup sees one; NO_CARD=1 takes it away.
cat > "$work/bin/nvidia-smi" << 'FAKE'
#!/bin/bash
[[ -z "${NO_CARD:-}" ]]
FAKE
printf '#!/bin/bash\n' > "$work/bin/nvidia-ctk"
chmod +x "$work/bin/nvidia-smi" "$work/bin/nvidia-ctk"
project_copy "$work/app"
cd "$work/app"

status=0
said="$(./setup-opensoundroom.sh 2>&1)" || status=$?
check "the first run succeeds" 0 "$status"
check ".env is private" 600 "$(stat -c %a .env)"
check ".env names the user" "$(id -u)" "$(sed -n 's/^OPENSOUNDROOM_UID=//p' .env)"
check "the token is private" 600 "$(stat -c %a secrets/api_token)"
check "the Hugging Face token starts empty" "600:0" "$(stat -c %a:%s secrets/hf_token)"
token="$(< secrets/api_token)"
check "the token is 64 characters" 64 "${#token}"
page="$(< secrets/page_token)"
check "the page key is private, 64 characters and not the token" "600:64:yes" \
    "$(stat -c %a secrets/page_token):${#page}:$([[ "$page" != "$token" ]] && echo yes || echo no)"
check "sign-in starts off" "600:0" "$(stat -c %a:%s secrets/page_passphrase_argon2)"
check "no secret is printed" "" "$(grep -F -e "$token" -e "$(< secrets/db_password)" <<< "$said" || true)"

check "a server with a card starts the model workers" gpu "$(sed -n 's/^COMPOSE_PROFILES=//p' .env)"
project_copy "$work/nocard"
(cd "$work/nocard" && NO_CARD=1 ./setup-opensoundroom.sh > /dev/null 2>&1)
check "a server without a card does not" "" "$(sed -n 's/^COMPOSE_PROFILES=//p' "$work/nocard/.env")"

check "the model store is made" yes "$([[ -d models/sound ]] && echo yes || echo no)"

before="$(cat .env secrets/* | sha256sum)"
./setup-opensoundroom.sh > /dev/null 2>&1
check "a second run changes nothing" "$before" "$(cat .env secrets/* | sha256sum)"

# refused NAME VALUE: the setup stops on this output folder.
refused() {
    status=0
    sed -i "s|^OPENSOUNDROOM_OUTPUT_DIR=.*|OPENSOUNDROOM_OUTPUT_DIR=$2|" .env
    ./setup-opensoundroom.sh > /dev/null 2>&1 || status=$?
    check "$1" 1 "$status"
}
refused "a missing output folder stops the setup" "$work/none"
refused "a bare name would be a Docker volume" "sounds"
sed -i "s|^OPENSOUNDROOM_OUTPUT_DIR=.*|OPENSOUNDROOM_OUTPUT_DIR=|" .env
sed -i "s|^OPENSOUNDROOM_CACHE_DIR=.*|OPENSOUNDROOM_CACHE_DIR=$work/nocache|" .env
status=0
./setup-opensoundroom.sh > /dev/null 2>&1 || status=$?
check "a missing cache folder stops the setup" 1 "$status"
sed -i "s|^OPENSOUNDROOM_CACHE_DIR=.*|OPENSOUNDROOM_CACHE_DIR=|" .env
sed -i "s|^OPENSOUNDROOM_OUTPUT_DIR=.*|OPENSOUNDROOM_OUTPUT_DIR=|" .env
sed -i "s|^OPENSOUNDROOM_MODELS_DIR=.*|OPENSOUNDROOM_MODELS_DIR=$work/nostore|" .env
status=0
said="$(./setup-opensoundroom.sh 2>&1)" || status=$?
check "a missing model folder stops the setup" 1 "$status"
check "and says how to fix it" yes "$([[ "$said" == *"mkdir -p '$work/nostore'"* ]] && echo yes || echo no)"
check "and does not make it" no "$([[ -e "$work/nostore" ]] && echo yes || echo no)"
mkdir "$work/nostore"
status=0
./setup-opensoundroom.sh > /dev/null 2>&1 || status=$?
check "an existing store gets its sound folder" "0:yes" "$status:$([[ -d "$work/nostore/sound" ]] && echo yes || echo no)"
# env_of NAME: its value in .env.
env_of() { sed -n "s/^$1=//p" .env; }
check "the page listens on this server only" "127.0.0.1" "$(env_of OPENSOUNDROOM_BIND)"
status=0
said="$(./setup-opensoundroom.sh --bind 192.0.2.10 2>&1)" || status=$?
check "--bind publishes the page on that address" "0:192.0.2.10:http://192.0.2.10:5773" \
    "$status:$(env_of OPENSOUNDROOM_BIND):$(env_of ORIGIN)"
./setup-opensoundroom.sh --published > /dev/null 2>&1
./setup-opensoundroom.sh --published > /dev/null 2>&1
check "--published adds the overlay once" "docker-compose.yaml:compose/published.yaml" "$(env_of COMPOSE_FILE)"
for address in 0.0.0.0 192.0.2.999; do
    status=0
    ./setup-opensoundroom.sh --bind "$address" > /dev/null 2>&1 || status=$?
    check "--bind $address is refused and changes nothing" "1:192.0.2.10" "$status:$(env_of OPENSOUNDROOM_BIND)"
done
check "and says that the page has no sign-in" yes "$([[ "$said" == *"no sign-in"* ]] && echo yes || echo no)"
./setup-opensoundroom.sh > /dev/null 2>&1
check "a later run keeps the address" 192.0.2.10 "$(env_of OPENSOUNDROOM_BIND)"
status=0
./setup-opensoundroom.sh --bind my-server > /dev/null 2>&1 || status=$?
check "a name is no address to listen on" "1:192.0.2.10" "$status:$(env_of OPENSOUNDROOM_BIND)"
./setup-opensoundroom.sh --bind 127.0.0.1 > /dev/null 2>&1
check "--bind 127.0.0.1 takes it back" "127.0.0.1:http://127.0.0.1:5773" "$(env_of OPENSOUNDROOM_BIND):$(env_of ORIGIN)"

check "and names the script that turns one on" yes \
    "$([[ "$(./setup-opensoundroom.sh --bind 192.0.2.10 2>&1)" == *scripts/set_passphrase.sh* ]] && echo yes || echo no)"
check "without a terminal nothing is asked" 0 \
    "$(wc -c < secrets/page_passphrase_argon2)"
./setup-opensoundroom.sh --bind 127.0.0.1 > /dev/null 2>&1

check "the setup starts nothing" "" "$(grep -E ' (up|run|pull|build)' "$DOCKER_LOG" || true)"
finish
