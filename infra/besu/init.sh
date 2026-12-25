#!/bin/bash
# Creates the private network once: one validator key and a matching genesis block, kept in a Docker volume.
set -euo pipefail
if [ -s /network/genesis.json ] && [ -s /network/validator.key ]; then
  echo "Besu network already exists"
  exit 0
fi
work=$(mktemp -d)
/opt/besu/bin/besu operator generate-blockchain-config --config-file=/config/network-config.json --to="$work/net" --private-key-file-name=key
cp "$work"/net/keys/*/key /network/validator.key
cp "$work/net/genesis.json" /network/genesis.json
chmod 644 /network/genesis.json
chmod 600 /network/validator.key
chown -R besu:besu /network /data
echo "Created the Besu network"
