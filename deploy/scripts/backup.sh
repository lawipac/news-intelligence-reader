#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
lock_operations
running=$(dc ps --status running -q reader)
cold_backup
if [[ -n "$running" ]]; then health; fi
