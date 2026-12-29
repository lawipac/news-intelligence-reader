#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
lock_operations
[[ $(uname -m) == x86_64 ]]
docker compose version
dc config -q
install -d -m 700 -o 10001 -g 10001 data secrets
install -d -m 700 backups
chmod 600 .env
need_space
load_release "${1:-.}"
[[ $(image) == "$(cat "${1:-.}/IMAGE")" ]]
[[ ! -f data/multi/accounts.sqlite || -s secrets/secrets/master.v1 ]] || { echo 'Restore the matching encryption key first'; exit 1; }
health
