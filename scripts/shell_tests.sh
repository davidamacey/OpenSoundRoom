#!/bin/bash
# Run every shell test. They use a stand-in for docker and start nothing.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
for test in tests/shell/test_*.sh; do
    echo "== $test"
    bash "$test"
done
