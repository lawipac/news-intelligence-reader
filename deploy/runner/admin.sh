#!/bin/bash
# Explicit operator actions. Never run this script as a CI job.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
kit=$PWD
root=/opt/gitea-runner
account=gitea-runner
home=/var/lib/gitea-runner
uid=$(id -u "$account")
[[ $EUID == 0 && $uid -ge 1000 && $(getent passwd "$account" | cut -d: -f6) == "$home" ]]
cd /
as_runner() {
  runuser -u "$account" -- env -i HOME="$home" USER="$account" PATH="$root/bin:/usr/bin:/bin" \
    XDG_RUNTIME_DIR="/run/user/$uid" DOCKER_HOST="unix:///run/user/$uid/docker.sock" "$@"
}
ctl() { as_runner systemctl --user "$@"; }
verify() { bash "$kit/install.sh" verify; }
case "${1:-}" in
  status)
    ctl --no-pager status reader-docker.service reader-disk.timer reader-runner.service ;;
  register)
    verify
    [[ -t 0 && ! -e "$home/.runner" && ! -L "$home/.runner" ]]
    echo 'Interactive registration only. Select the Reader repository token, ubuntu-dev-reader-01 and the reviewed label.'
    as_runner bash -c 'cd "$HOME"; umask 077; exec act_runner register --config /opt/gitea-runner/config.yaml'
    as_runner chmod 600 "$home/.runner" ;;
  enable)
    verify
    [[ "${2:-}" == isolation-reviewed && -s "$home/.runner" && ! -L "$home/.runner" ]]
    [[ $(stat -c '%u:%a' "$home/.runner") == "$uid:600" ]]
    as_runner python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if d["address"].rstrip("/")=="https://git.lawipac.com" and d["name"]=="ubuntu-dev-reader-01" else 1)' "$home/.runner"
    ctl is-active --quiet reader-disk.timer
    ctl enable --now reader-runner.service ;;
  pause) ctl disable --now reader-runner.service ;;
  maintenance)
    if ctl is-active --quiet reader-runner.service; then echo 'Pause builds first'; exit 1; fi
    as_runner "$root/bin/guard.sh" || { echo 'Check disk and rootless engine before cleanup'; exit 1; }
    as_runner docker system df
    if [[ "${2:-}" == trim-cache ]]; then
      as_runner docker builder prune --force --filter until=48h --keep-storage 25GB
    fi ;;
  retire)
    [[ "${2:-}" == preserve-state ]]
    ctl disable --now reader-runner.service reader-disk.timer reader-docker.service
    loginctl disable-linger "$account"
    echo 'Runner disabled. Account, data, policy and credentials retained.' ;;
  *) echo 'Use status | register | enable isolation-reviewed | pause | maintenance [trim-cache] | retire preserve-state'; exit 2 ;;
esac
