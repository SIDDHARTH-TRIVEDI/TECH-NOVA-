#!/bin/bash
# Prepares the private network, kept in a Docker volume:
#   a new network       four validators, and test ETH for the platform's account from the first block
#   an existing network keys for the validators it does not have yet. Its blocks and records stay as they are
# Two steps of scripts/upgrade-network, for a network from before there were four validators:
#   init.sh test-eth      adds test ETH from a future block. The first node must be running
#   init.sh copy-blocks   gives the other nodes a copy of the first node's blocks. All nodes must be stopped
set -euo pipefail
besu=/opt/besu/bin/besu
net=/network
hosts=(besu besu-2 besu-3 besu-4)
keys=("$net/validator.key" "$net/validator-2.key" "$net/validator-3.key" "$net/validator-4.key")
reward=1000000000000000000 # 1 test ETH per block. It has no value outside this network
work=$(mktemp -d)

account() { # the address of a private key
  (umask 077 && printf '0x%s' "${1#0x}" > "$work/account.key")
  $besu public-key export-address --node-private-key-file="$work/account.key" --to="$work/address" > /dev/null
  rm "$work/account.key"
  cat "$work/address"
}

generate() { # $1: how many keys   $2: the network configuration
  sed "s/\"count\": [0-9]*/\"count\": $1/" "$2" > "$work/config.json"
  rm -rf "$work/net"
  $besu operator generate-blockchain-config --config-file="$work/config.json" --to="$work/net" --private-key-file-name=key > /dev/null
}

running() { (exec 3<> "/dev/tcp/$1/8545") 2> /dev/null; }

if [ "${1:-}" = copy-blocks ]; then
  for host in "${hosts[@]}"; do if running "$host"; then echo "Stop $host first"; exit 1; fi; done
  for n in 2 3 4; do
    rm -rf "/data-$n"/{database,caches,DATABASE_METADATA.json,VERSION_METADATA.json}
    cp -a /data/{database,caches,DATABASE_METADATA.json,VERSION_METADATA.json} "/data-$n/"
  done
  echo "Every node has the same blocks now"
elif [ "${1:-}" = test-eth ]; then
  if grep -q miningbeneficiary "$net/genesis.json"; then echo "This network already has test ETH"; exit 0; fi
  exec 3<> /dev/tcp/besu/8545
  question='{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}'
  printf 'POST / HTTP/1.0\r\nHost: besu\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s' ${#question} "$question" >&3
  [[ $(cat <&3) =~ \"result\":\"(0x[0-9a-f]+)\" ]]
  block=$((BASH_REMATCH[1] + 60)) # two minutes ahead: all nodes must have this change before the block is made
  to=$(account "${BESU_SIGNER_KEY:?}")
  cp "$net/genesis.json" "$net/genesis-before-test-eth.json"
  change="\"transitions\" : { \"qbft\" : [ { \"block\" : $block, \"blockreward\" : \"$reward\", \"miningbeneficiary\" : \"$to\" } ] },"
  # Only the configuration changes. The genesis block, and so every existing record, stays the same.
  sed "0,/\"zeroBaseFee\"/s//$change\n    \"zeroBaseFee\"/" "$net/genesis-before-test-eth.json" > "$work/genesis.json"
  grep -q miningbeneficiary "$work/genesis.json"
  cp "$work/genesis.json" "$net/genesis.json"
  echo "From block $block, each block adds 1 test ETH to $to"
elif [ -s "$net/genesis.json" ] && [ -s "${keys[0]}" ]; then
  missing=()
  for key in "${keys[@]}"; do [ -s "$key" ] || missing+=("$key"); done
  if [ ${#missing[@]} -gt 0 ]; then
    generate ${#missing[@]} /config/network-config.json
    made=("$work"/net/keys/*/key)
    for i in "${!missing[@]}"; do cp "${made[$i]}" "${missing[$i]}"; done
    echo "Added keys for ${#missing[@]} more validators"
  else
    echo "Besu network already exists"
  fi
else
  to=$(account "${BESU_SIGNER_KEY:?}")
  sed "s/\"requesttimeoutseconds\": 4/&, \"blockreward\": \"$reward\", \"miningbeneficiary\": \"$to\"/" /config/network-config.json > "$work/template.json"
  generate ${#keys[@]} "$work/template.json"
  made=("$work"/net/keys/*/key)
  for i in "${!keys[@]}"; do cp "${made[$i]}" "${keys[$i]}"; done
  cp "$work/net/genesis.json" "$net/genesis.json"
  echo "Created the Besu network with ${#keys[@]} validators"
fi

if [ -s "$net/static-nodes.json" ] && [ "$net/static-nodes.json" -nt "${keys[3]}" ]; then exit 0; fi
nodes=()
for i in "${!keys[@]}"; do
  $besu public-key export --node-private-key-file="${keys[$i]}" --to="$work/public" > /dev/null
  public=$(cat "$work/public")
  nodes+=("\"enode://${public#0x}@${hosts[$i]}:30303\"")
done
(IFS=,; echo "[${nodes[*]}]") > "$net/static-nodes.json"

chmod 644 "$net"/*.json
chmod 600 "${keys[@]}"
chown -R besu:besu "$net"
for folder in /data /data-2 /data-3 /data-4; do if [ -d "$folder" ]; then chown -R besu:besu "$folder"; fi; done
