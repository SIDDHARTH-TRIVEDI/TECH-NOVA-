#!/bin/sh
# Run this once if your installation is older than the four validators. It keeps every block and record, adds three
# validators, and adds test ETH for MetaMask. Running it again is safe.
set -eu
cd "$(dirname "$0")/.."
nodes="besu besu-2 besu-3 besu-4"
docker compose build # first, so that nothing is touched when a download fails
docker compose up -d --wait besu
docker compose run --rm --no-deps besu-init test-eth
docker compose stop $nodes
docker compose run --rm --no-deps besu-init copy-blocks
docker compose up -d --wait
docker compose logs --no-log-prefix --tail 1 besu-validators
