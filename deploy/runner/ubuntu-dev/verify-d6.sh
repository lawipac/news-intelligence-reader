#!/bin/bash
set -euo pipefail
[[ $EUID == 0 && $(id -u gitea-runner) == 1003 ]]
cd /opt/gitea-runner
sha256sum --quiet -c engine.sha256
sha256sum --quiet -c runner.sha256
for unit in reader-runner.service reader-disk.timer reader-disk.service reader-docker.service; do cmp "$unit" "/etc/systemd/user/$unit"; done
asuser() {
  runuser -u gitea-runner -- env -i HOME=/var/lib/gitea-runner USER=gitea-runner PATH=/opt/gitea-runner/bin:/usr/bin:/bin XDG_RUNTIME_DIR=/run/user/1003 DOCKER_HOST=unix:///run/user/1003/docker.sock "$@"
}
systemctl is-active --quiet reader-ci-egress.service
nft list table inet reader_ci_1003 | grep -q 'skuid 1003 .*reject'
cg=/sys/fs/cgroup/user.slice/user-1003.slice
[[ $(cat "$cg/memory.max") == 6442450944 && $(cat "$cg/pids.max") == 2048 && $(cat "$cg/memory.swap.max") == 0 ]]
awk '$1 != 3*$2 {exit 1}' "$cg/cpu.max"
filters=$(bpftool cgroup show "$cg/user@1003.service" effective)
[[ $filters == *cgroup_inet_egress* && $filters == *cgroup_inet_ingress* ]]
asuser /opt/gitea-runner/bin/guard.sh
asuser systemctl --user is-active reader-docker.service reader-disk.timer
[[ $(asuser systemctl --user show reader-disk.service -p Result --value) == success ]]
asuser act_runner --version
asuser act_runner config runner-file --config /opt/gitea-runner/config.yaml
asuser systemctl --user show reader-runner.service -p UnitFileState -p ActiveState -p MainPID
echo 'Engine, runner files, disk and policy checks passed'
