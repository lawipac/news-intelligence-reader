# Installation runbook for ubuntu-dev

**3I.12D.6 host state** — See the [installed profile](ubuntu-dev/README.md). The engine and inactive runner are installed. Do not use the combined first-install commands or generic admin.sh on this host. Registration and activation remain pending.

These are future operator actions. No part of the offline review authorizes changes. The kit will refuse an existing account or installation. Run one deployment at a time from a private root-owned directory. Require Python 3.11 or newer.

## 1. Review before changing the host

1. Confirm the VM name, system backups and restore path. Record current service status, ports, disk, kernel, active firewall and AppArmor policy. Compare MariaDB, BIND, Postfix, Dovecot and other existing services before and after each stage.
2. Check the transfer digest against an independently trusted copy, extract with ordinary user permissions and verify SHA256SUMS inside the extracted directory. Move the reviewed files to a root-owned directory. Keep the source and binary directories outside the runner home. Never run a privileged helper from a runner checkout.
3. Confirm no existing gitea-runner user or group, runner home or conflicting unit names. Confirm the host can allocate at least 65,536 non-overlapping subordinate IDs in both subuid and subgid. Confirm user systemd, AppArmor user namespaces, cgroup v2 delegation, BPF filtering, slirp4netns and sufficient free space. A pending reboot blocks installation.
4. Run the read-only prerequisite inventory first. On the target the initial preflight is expected to report missing tools. Review dependency changes before authorizing installation.

~~~bash
cd /opt/reader-runner-kit
sha256sum -c SHA256SUMS
bash install.sh plan
sudo bash install.sh preflight
apt-get -s install --no-install-recommends uidmap slirp4netns iptables dbus-user-session apparmor linux-tools-common linux-tools-$(uname -r)
~~~

## 2. Prepare approved artifacts

Use a trusted staging host with a clean directory. Select exact stable releases after comparing release notes with Gitea 1.24.6, Docker's rootless requirements and the Ubuntu security advisories. Check upstream signatures or independently published digests **before extraction**. Never blindly use a checksum obtained alongside an untrusted download. Keep an audit record of artifact URLs, archive digests, verification method, package versions and selected platform.

| Inputs | Trusted upstream | Files in stage |
|---|---|---|
| Linux AMD64 act_runner | [Gitea runner](https://docs.gitea.com/1.24/usage/actions/act-runner/) | act_runner |
| Matching engine and rootless extras archives | [Docker stable static binaries](https://download.docker.com/linux/static/stable/x86_64/) | docker, dockerd, containerd, containerd-shim-runc-v2, ctr, docker-init, docker-proxy, runc, dockerd-rootless.sh, rootlesskit |
| Buildx Linux AMD64 | [Docker Buildx releases](https://github.com/docker/buildx/releases) | docker-buildx |
| Compose Linux AMD64 | [Docker Compose releases](https://github.com/docker/compose/releases) | docker-compose |

Use separate empty extraction directories as an unprivileged operator. Copy only the files listed above, flattening the archive directories and renaming the versioned tools. Avoid a system-wide Docker daemon or a global socket. Stage the actual executables as regular files. Keep the matching Docker extras and engine versions together. Pin a reviewed CI job image by OCI digest in the lawipac namespace. It must already be available to the private daemon before the first job, either via a controlled offline load or an approved registry pull. Confirm its architecture and required shell and build utilities. An existing Reader application image is unsuitable as the general build environment.

Copy lock.example.json to lock.json in that staging directory. Fill the four versions without a v prefix, the verified digest of the job image, and the exact destination IPv4 addresses for Gitea, DNS and approved mirrors. Do not put secrets in the lock. Once the upstream files are authenticated, from the kit directory produce a per-file inventory with

~~~bash
stage=/opt/reader-runner-input
(cd "$stage" && sha256sum act_runner docker dockerd dockerd-rootless.sh containerd containerd-shim-runc-v2 ctr docker-init docker-proxy runc rootlesskit docker-buildx docker-compose)
~~~

Enter each digest against the corresponding basename. Keep the reviewed manifest and its independent digest under administrator control. A changed lock requires a fresh review. Run validation before allowing user creation. Confirm the staged runner's generated config supports docker_host set to a dash, empty allowed mounts, container labels, job limits and the chosen registration flags. Reject versions that do not support the restrictions.

~~~bash
bash install.sh validate "$stage"
~~~

## 3. Provision only after host approval

Approve prerequisites separately. If the simulation would disrupt existing services, stop. Review changes to alternatives and firewall dependencies. Do not reboot automatically. Confirm bpftool works for this kernel. Install no rootful Docker service.

~~~bash
sudo apt-get install --no-install-recommends uidmap slirp4netns iptables dbus-user-session apparmor linux-tools-common linux-tools-$(uname -r)
sudo bash install.sh preflight
sudo bash install.sh install "$stage"
sudo bash install.sh verify
~~~

The combined install stages the runner binary and user units, creates the locked nologin account, installs a path-specific AppArmor exception and slice limits, enables lingering and starts only the rootless engine and disk timer. Require both engine and inactive runner staging approvals before executing it. The runner daemon remains disabled. No registration or CI job is submitted. A failure can leave files or an account behind. Follow UNINSTALL.md before attempting another installation.

Run the isolation checklist in SECURITY.md. Verify the actual user manager, AppArmor profile, engine identity, UID mapping, network controls, logging and service limits on Ubuntu. Resolve any failures before registration.

## 4. Repository registration requires separate approval

Open the Reader repository's Settings → Actions → Runners. Verify the correct owner and repository. Use a fresh registration token only in the runner's interactive, private, unrecorded terminal prompt. Never paste it into chat, a script, command argument or CI log. Confirm the selected runner version protects input. Stop if it echoes the token. Register to https://git.lawipac.com with the name ubuntu-dev-reader-01. Retain only the reviewed reader-linux-amd64 Docker label, including the image digest from config.yaml. Reject any host execution label.

~~~bash
sudo bash admin.sh register
~~~

Inspect the registration scope in Gitea, the mode of the identity file and the rendered configuration. Avoid printing the identity file. Before activation ensure Actions permissions, eligible trusted jobs and protected branches have been reviewed. Clear or review pending jobs before enabling. Run the following only after isolation tests and activation approval.

~~~bash
sudo bash admin.sh enable isolation-reviewed
sudo bash admin.sh status
~~~

Use tests/smoke.yaml.example only after a separate workflow approval. No deployment to the News VPS is part of the smoke test. Check job filesystem, network and resource isolation again with a synthetic job before enabling any publication rights.
