# Phase 3I.12D.4 · Offline verification

## Tested

- Windows backend virtual environment ran nine runner unit tests and the Reader migration snapshot test. All passed. The runner suite uses temporary fixture artifacts and mocks account, filesystem policy and service operations. The mocked provisioning call prints the expected success message only inside the test. No host is provisioned.
- A disposable x86-64 Linux guest with no network adapter ran the nine runner tests in a read-only Python container with a temporary /tmp. The guest also used Docker Engine 28.5.1 for the synthetic Reader drill. No external addresses, user credentials or real articles were used.
- Covered corrupt or absent executables, digest and tag policy, blocked IPs, resource ceilings, missing egress filter, low disk, duplicate installation, failed activation cleanup and successful installation without registration.
- The shell guard simulation accepts the reserve boundary and rejects a low disk, rootful daemon and incorrect socket. Shell syntax and Python lint checks passed.
- The revised Reader harness uses a dedicated Docker volume with subpaths and changes ownership only inside its namespace. The guest checked readiness, mocked login, credential reuse, provider outage recovery, snapshot export and restore, replacement and rollback. It exercised the same v3H.26 image on both sides with a short smoke interval. The deployment harness deliberately keeps a volume for inspection. This guest discards all state on shutdown.

## Reproduce from the repository root

~~~bash
python3 -B -m unittest discover -s deploy/runner/tests -v
bash deploy/runner/tests/guard-test.sh
for file in deploy/runner/*.sh deploy/runner/tests/*.sh deploy/tests/container.sh; do bash -n "$file" || exit 1; done
~~~

The optional Linux drill requires a disposable daemon supporting Docker volume subpaths, a preloaded Reader image and no network. From the repository root run

~~~bash
docker run --rm --read-only --network none --tmpfs /tmp -v "$PWD/deploy/runner:/runner:ro" news-intelligence-reader:3h.26 python -B -m unittest discover -s /runner/tests -v
DURATION=1 sh deploy/tests/container.sh news-intelligence-reader:3h.26
~~~

## Live gates still open

The guest engine ran as root. Actual subordinate UID mappings, Ubuntu AppArmor parsing, systemd boot timing, egress enforcement, resource contention, approved executable versions, Gitea registration, runner compatibility, image authentication and workflow scheduling require later testing. No VM or service on the user's network was accessed. There is no live build, registry push or production release in this stage.

## Engine stage on ubuntu-dev

Phase 3I.12D.5 installed only the Docker engine, CLI and build plugins. Ubuntu archive packages were checked against the local signed repository indexes. The private installation in /opt/gitea-runner uses docker.io 29.1.3-0ubuntu4.1, containerd 2.2.2-0ubuntu1.2, runc 1.4.0-0ubuntu1, Buildx 0.30.1 and Compose 2.40.3. The binary and package digests are in engine.sha256 and ubuntu-debs.sha256 on the host. These extracted binaries require explicit security updates. The OS manages uidmap, rootlesskit, slirp4netns and two libraries. The system RootlessKit AppArmor profile was already loaded. No new profile or rootful daemon was necessary.

The locked gitea-runner user has lingering enabled. Its reader-docker.service started with cgroup v2 and overlayfs. The slice limits were 300% CPU, 6 GiB memory, zero swap and 2048 tasks. IPAddressDeny=any has no exceptions yet. Effective ingress and egress BPF filters were present in the user manager and test container. A synthetic loopback TCP connection in the user manager timed out. Check effective filters on the descendant, as the parent slice may show an empty direct attachment list.

A local BusyBox build ran without network or external pulls. Container UID 10001, disabled privilege escalation, zero effective capabilities, a half-core limit, 64 MiB and 24 tasks were verified. CPU throttling occurred and a named volume subpath preserved synthetic data. Test containers, image and volume were removed. All 48 previously running system services remained running. The pre-existing nginx failure was left alone. The new user's unrelated Snap prompting client fails because its home is outside /home. Host Snap configuration was left unchanged.

No Gitea access, registration, disk timer, CI jobs or host reboot in this phase. A follow-up installer must adopt the existing engine without overwriting its baseline or enabling IP access prematurely.
