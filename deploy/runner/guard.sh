#!/bin/bash
set -euo pipefail
[[ $(id -un) == gitea-runner && $DOCKER_HOST == "unix:///run/user/$(id -u)/docker.sock" ]]
[[ $(docker info --format '{{json .SecurityOptions}}') == *name=rootless* ]]
free=$(df -PB1 /var/lib/gitea-runner | awk 'NR==2 {print $4}')
(( free >= 30*1024*1024*1024 )) || { echo 'CI disk reserve reached' >&2; exit 1; }
