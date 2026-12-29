#!/bin/bash
# The throw-away PostgreSQL and Redis of the database tests.
# Provenance: copied from OpenPapers' scripts/db_stack.sh (commit 18bf766).
#
#   scripts/db_stack.sh up     build and start, wait until healthy, print the variables to export
#   scripts/db_stack.sh env    print the variables
#   scripts/db_stack.sh down   stop and discard (the data lives in memory)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
compose=(docker compose --env-file /dev/null -f docker-compose.test.yaml)

# These protect nothing: loopback only, data in memory.
print_env() {
    cat << 'VARS'
export MIGRATION_TEST_URL=postgresql+psycopg://opensoundroom:opensoundroom-test@127.0.0.1:5775/opensoundroom_test
export OPENSOUNDROOM_DB_HOST=127.0.0.1
export OPENSOUNDROOM_DB_PORT=5775
export OPENSOUNDROOM_DB_NAME=opensoundroom_test
export OPENSOUNDROOM_DB_USER=opensoundroom
export OPENSOUNDROOM_DB_PASSWORD=opensoundroom-test
export OPENSOUNDROOM_REDIS_URL=redis://127.0.0.1:5776/0
VARS
}

case "${1:-}" in
    up)
        timeout 1800 "${compose[@]}" up -d --build --wait --wait-timeout 300
        print_env
        ;;
    env)
        print_env
        ;;
    down)
        timeout 300 "${compose[@]}" down -v --remove-orphans
        ;;
    *)
        echo "usage: scripts/db_stack.sh up|env|down" >&2
        exit 2
        ;;
esac
