# ubuntu-dev · Phase 3I.12D.8A

Runner 1 is active. [Synthetic run 1](https://git.lawipac.com/lawipac/news-intelligence-reader/actions/runs/1) passed in 25 seconds on temporary branch verify/reader-d8, subsequently deleted. Main stayed at a0fd961. The job had loopback only, no Docker socket or runner credentials mounted at the tested paths, no capabilities, no new privileges and a 512-task ceiling. Its parent user slice limits all runner processes together to three CPUs, 6 GiB and 2,048 tasks. Limits were inspected without saturation. Job containers and job volumes were removed. The Node cache remains.

AppArmor blocked rootless Docker socket access with PrivateTmp enabled. The approved /etc/systemd/user/reader-runner.service.d/activation.conf contains the settings in activation.conf below. Only this service uses the dedicated mode 0700 runtime directory. Programs ignoring TMPDIR can still access shared /tmp. AppArmor and firewall policies stayed enabled.

To roll back when idle, stop reader-runner.service in the runner user manager, remove the administrator activation marker and this drop-in, then reload the user manager. Keep registration and Docker data intact. The original startup failure will recur if reactivated without a compatible fix.

## Registration history · 3I.12D.7

Gitea registered ubuntu-dev-reader-01 v6.2.1 as runner 1 for lawipac/news-intelligence-reader (repository 26) only. The local identity matched and the runner account owns the credential file with mode 0600. The activation file remains absent. The service stayed inactive, Gitea recorded zero tasks and the running system service list was unchanged. Rootless Docker and disk monitoring stayed active. Leave the runner offline until activation is approved.

## Historical pre-registration checks

Host-specific snapshot for UID 1003. No credentials. Do not reuse the UID, address or policy on other machines. The offline ZIP and generic admin.sh target a different provisioning layout. Use the read-only installed helper on this host.

~~~bash
sudo /opt/gitea-runner/verify-d6.sh
~~~

In 3I.12D.6A the installed runner was upgraded to [6.2.1](https://dl.gitea.com/gitea-runner/6.2.1/), SHA256 86e379c4b012f747c764a1e675e53dde6f6b9cccd728d570296f30287b71064e. The verified 5.4.1 rollback files are in /opt/gitea-runner/rollback-5.4.1.dNPXTccM. Configuration stayed unchanged. Restricted HTTPS returned Gitea 29.0.0 and healthy database and cache checks. All 50 previously running system services remained active. The runner is unregistered and inactive. Job dispatch and authenticated compatibility remain untested.

Original 3I.12D.6 baseline used [Gitea Runner 5.4.1](https://dl.gitea.com/gitea-runner/5.4.1/) Linux AMD64 at /opt/gitea-runner/bin/act_runner. SHA256 7c4b1bd1fbc0d0dfb5a09bfa70b89e550a0af15fc90a911df7ccaeb348143508. Gitea 1.24.6 predates the [6.x minimum](https://gitea.com/gitea/runner/releases/tag/v6.0.0). The server was subsequently upgraded to 29.0.0.

The root-owned /opt/gitea-runner directory contains config.yaml, reader-ci.nft, verify-d6.sh, copies of the three user units and runner.sha256. The system manager loads reader-ci-egress.service and drop-ins under user@1003.service.d (90-reader-ci.conf) and user-1003.slice.d (91-reader-egress.conf). The additional table inet reader_ci_1003 restricts only this UID to local DNS and the verified HTTPS IPv6 address. The rule is IP and port specific. Shared virtual hosts on this IP are not distinguished. Recheck DNS and policy after proxy changes or firewall reloads. Preserve both network controls until after disabling the runner and removing the allow exception during any retirement. Never flush unrelated tables.

The user units in /etc/systemd/user apply only to gitea-runner. The disk timer checked the 30 GiB reserve twice successfully. The runner service is enabled but gated on both /var/lib/gitea-runner/.runner and the administrator-controlled /opt/gitea-runner/activation-approved file. Both were absent. The runner was never started. A reboot and authenticated operation remain untested.

The pinned job image manifest was verified via HTTPS. Image layers were not pulled. The initial job configuration requests no network, no privileged mode and no Docker socket. Before activation, stage the job image separately, validate registration scope and review the job network and artifact policy. No repository secrets or production credentials were used.

All 50 previously running system services remained active. Main process IDs and activation timestamps for MariaDB, BIND, Postfix, Dovecot, SSH and Webmin were unchanged. The existing nginx and Snap prompting-client failures remain separate.
