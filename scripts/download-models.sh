#!/bin/bash
# Get the models, in a running app: see backend/opensoundroom/registry/cli.py.
#   scripts/download-models.sh [--accept ID | ID]
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
exec docker compose exec -T api python -m opensoundroom.registry.cli "$@"
