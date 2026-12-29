#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
dc ps
du -sh data backups
docker stats --no-stream "$(dc ps -q reader)"
