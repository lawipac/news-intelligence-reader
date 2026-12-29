#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
dc config -q
dc exec -T reader python /app/probe.py --ready
