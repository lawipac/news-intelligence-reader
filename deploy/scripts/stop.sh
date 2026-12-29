#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
lock_operations
dc stop reader
