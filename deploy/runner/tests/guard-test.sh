#!/bin/bash
# Source the real guard in a subshell. Shell functions simulate the host and Docker.
set -euo pipefail
cd "$(dirname "$0")"
id() { if [[ $1 == -un ]]; then echo gitea-runner; else echo 1234; fi; }
docker() { echo "$engine"; }
df() { printf 'fake disk\nvolume 0 0 %s\n' "$bytes"; }
test_case() {
    DOCKER_HOST=$1
    bytes=$2
    engine=$3
    bash -c 'source ../guard.sh'
}
export -f id docker df
export bytes engine DOCKER_HOST
socket=unix:///run/user/1234/docker.sock
test_case "$socket" 32212254720 name=rootless
if test_case "$socket" 32212254719 name=rootless; then exit 1; fi
if test_case "$socket" 32212254720 name=rootful; then exit 1; fi
if test_case unix:///var/run/docker.sock 32212254720 name=rootless; then exit 1; fi
echo 'Guard policy passed'
