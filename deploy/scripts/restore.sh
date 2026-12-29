#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
lock_operations
dir=$(realpath "${1:?Pass the verified private backup directory}")
[[ "$dir" == "$PWD"/backups/* && ! -L data && ! -L secrets ]]
(cd "$dir"; sha256sum --check SHA256SUMS)
tag=$(cat "$dir/IMAGE")
[[ $(docker image inspect -f '{{.Id}}' "$tag") == "$(cat "$dir/IMAGE_ID")" ]]
need_space
stage=$(mktemp -d "$PWD/.restore.XXXXXXXX")
tar -xzf "$dir/state.tgz" -C "$stage"
[[ -d $stage/data && -d $stage/secrets ]]
cold_backup
mv data secrets "$backup/"
if [[ -f compose.override.yaml ]]; then mv compose.override.yaml "$backup/saved-override.yaml"; fi
mv "$stage/data" "$stage/secrets" .
rmdir "$stage"
cp -a "$dir/.env" "$dir/compose.yaml" .
if [[ -f "$dir/compose.override.yaml" ]]; then cp -a "$dir/compose.override.yaml" .; fi
[[ $(image) == "$tag" ]]
health
