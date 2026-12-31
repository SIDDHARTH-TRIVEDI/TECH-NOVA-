#!/bin/sh
# Creates .env with random secrets. An existing .env is never changed.
set -eu
cd "$(dirname "$0")/.."
if [ -f .env ]; then
  echo ".env already exists, so nothing was changed."
  exit 0
fi
random() { od -An -tx1 -N "$1" /dev/urandom | tr -d ' \n'; }
umask 077
sed \
  -e "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$(random 24)/" \
  -e "s/^JWT_SECRET=$/JWT_SECRET=$(random 32)/" \
  -e "s/^MASTER_KEY=$/MASTER_KEY=$(random 32)/" \
  -e "s/^BESU_SIGNER_KEY=$/BESU_SIGNER_KEY=$(random 32)/" \
  .env.example > .env.new
mv .env.new .env
echo "Created .env with new random secrets. Keep a copy of MASTER_KEY: without it, stored evidence cannot be opened."
