#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]] || { echo 'Run as root on the Docker host'; exit 1; }
[[ -f .env ]] || { echo 'Copy .env.example to .env and review it'; exit 1; }
dc() { docker compose "$@"; }
image() { dc config --images | head -1; }
need_space() {
  local kb
  kb=$(du -sk data secrets | awk '{s+=$1} END {print s}')
  (( $(df -Pk . | awk 'END {print $4}') > kb + 524288 )) || { echo 'Insufficient free space'; exit 1; }
}
load_release() {
  local dir=$1 tag id
  (cd "$dir" && sha256sum --check SHA256SUMS)
  tag=$(cat "$dir/IMAGE")
  id=$(cat "$dir/IMAGE_ID")
  [[ $tag =~ ^news-intelligence-reader:[a-z0-9._-]+$ && $id =~ ^sha256:[0-9a-f]{64}$ ]]
  if docker image inspect "$tag" >/dev/null 2>&1; then
    [[ $(docker image inspect -f '{{.Id}}' "$tag") == "$id" ]] || { echo 'Refusing a reused tag'; exit 1; }
  else
    docker load -i "$dir/reader-linux-amd64.tar.gz"
  fi
  [[ $(docker image inspect -f '{{.Id}} {{.Os}}/{{.Architecture}}' "$tag") == "$id linux/amd64" ]]
}
health() {
  dc up -d --wait --wait-timeout 120 reader
  dc exec -T reader python /app/probe.py --ready
}
cold_backup() {
  need_space
  backup="backups/$(date -u +%Y%m%dT%H%M%SZ)-$$"
  install -d -m 700 "$backup"
  dc stop reader
  cp -a .env compose.yaml "$backup/"
  if [[ -f compose.override.yaml ]]; then cp -a compose.override.yaml "$backup/"; fi
  image > "$backup/IMAGE"
  docker image inspect -f '{{.Id}}' "$(image)" > "$backup/IMAGE_ID"
  tar -czf "$backup/state.tgz" data secrets
  tar -tzf "$backup/state.tgz" >/dev/null
  (cd "$backup"; sha256sum state.tgz .env IMAGE IMAGE_ID *.yaml > SHA256SUMS)
  echo "Private backup saved in $backup"
}
lock_operations() {
  exec 9>.maintenance.lock
  flock -n 9 || { echo 'Another maintenance operation is running'; exit 1; }
}
