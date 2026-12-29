#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
lock_operations
dir=$(realpath "${1:?Pass the new release directory}")
need_space
load_release "$dir"
tag=$(cat "$dir/IMAGE")
[[ $tag != "$(image)" ]] || { echo 'Already selected'; exit 1; }
cold_backup
sed -i "s|^READER_IMAGE=.*|READER_IMAGE=$tag|" .env
[[ $(image) == "$tag" ]]
echo "If verification fails run scripts/rollback.sh $backup after review"
health
