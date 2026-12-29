# Phase 3I.12D.11 · Deployment agent

The agent is separate from the CI job and Reader image. No production private key, live feed or VPS credentials are part of this kit.

## 11M automatic updates

Enabled during private review and retained after [public cutover](../VERIFICATION.md).

This supersedes the paused setup below. Gitea is authoritative and GitHub is a mirror. Only successful push builds of the current main head with the pinned workflow, expected runner and job, matching publisher receipt and supported compatibility declaration qualify. Run IDs above 11 are the sequence. Intermediate revisions may be skipped.

On ubuntu-dev, reader-promote.timer checks every minute. Root-owned modules in /usr/local/lib/reader-promote use a dedicated read:repository token and seed in /etc/reader-signing. Only signed releases go to /var/lib/reader-signed/stable.json. The forced SSH command serves only this file to News. The unprivileged reader-receive.timer job on News checks every minute with a pinned host key and verifies signatures and ordering. The privileged deployment timer polls every five minutes plus jitter and observes replacements for five minutes. Check systemctl list-timers and journalctl for each job. Read deployment/view/status.json while the CLI lock is held.

Set policy.json to manual before merging any incompatible, migration, credential-format or uncertain change. Only schema 1 with migration none and rollback compatibility is accepted automatically. Review runner or workflow changes independently and install trusted host modules separately. Never execute checkout code in the signer. Keep keys and sequence state backed up outside Git.

To suspend switches on News, stop reader-deploy.timer, let active work finish and run reader-deploy pause. Disable the timer and remove the enabled flag for durable shutdown. Check backups before reader-deploy rollback. Publish a fresh digest after rollback. Review pending releases before restoring the flag, running reader-deploy resume and enabling the timer with --now.

## 11L controlled private review

A transient systemd timer scheduled one poll with a read-only candidate manifest mounted over the normal inbox for that unit only. Gitea run 11 built documentation-only revision a2a54d54be543a5384de7bd41e4e5d84f4c6e8ca. The signed image passed ten observation checks. The agent paused and an operator rollback restored run 10, also passing ten checks. Each systemd transaction took about 314 seconds including observation. This measures transaction duration, not downtime.

Windows HTTPS checks passed for both images. Both snapshots verified 745 entries each. All 718 recording hashes and three key file hashes matched. Twenty SQLite databases passed integrity checks with unchanged table counts. The stable manifest and Compose configuration stayed unchanged. The production timer remains disabled. Run 11 is quarantined. Use a new digest and sequence 3 or higher for the next release. Continuous release delivery and failure-triggered rollback on the live site were outside this test.

## 11K private deployment

Gitea run 10 produced revision 97c0cbc15160932c6915ef325b55cf76d244c019 and digest sha256:d6dc3c5fa193c4e40e5ba2ea7c863d0400a63681819a648c5fa1b7fb9434d371. The manual baseline was signed, verified and bootstrapped paused. Keep the timer disabled and the Windows Reader stopped. The prior LAN override is backed up and must stay out of use until ingress restrictions are approved.

The snapshot verified 707 files including 686 recordings and 20 SQLite databases. Integrity and all original table counts passed after startup. Miniflux and all three Studios responded to health checks. The temporary SSH tunnel served the frontend, assets and readiness endpoint with the configured Host header. A wrong host returned 403 and direct LAN access failed as intended. Authenticated browser use requires a private HTTPS route. No public routing changed.

For a fallback, stop the VPS Reader before restarting Windows. Preserve any new VPS writes and reconcile them first. Never run both schedulers. Do not rerun bootstrap or restore over populated storage.

## 11J installation record

The News VPS agent passed 18 offline tests against the installed modules. The service is inactive and the timer disabled. The activation flag, stable manifest and initial state are absent. The operations view is configured as a read-only mount. No Reader container was created.

The dedicated read:package credential retrieved the same linux/amd64 manifest by tag and digest as the publisher ledger. No layers were pulled. The signing seed stays in a root-only directory on ubuntu-dev. The runner account could not read it. News verified a one-time challenge with its pinned public key, rejected altered content and rejected a release signed by another key. No production release was signed. Before bootstrap, verify a compatible baseline, migration and restricted ingress. Automated manifest delivery remains pending.

## Trust and handoff

* The trusted post-CI finalizer calls feed.py finalize with a reviewed policy JSON file, one publisher ledger record, a successful Gitea run record, an owner-only 32-byte Ed25519 private seed and the output path. Use Python 3.12+ and the project's locked cryptography dependency. Keep the signing key outside source, jobs and the registry. The signer checks the exact full commit, package digest, version tag, source repository, successful outcome, main ref and run ID before signing canonical JSON. The approved policy selects a monotonically increasing sequence and the required schema versions.
* The unprivileged receiver uses feed.py receive with an envelope file, a pinned raw 32-byte public key and an absolute inbox path. It serializes handoffs and rejects older sequences or run IDs. Use /var/lib/reader-releases/stable.json for the eventual handoff. The receiver has no Docker socket, root or application data access. The Linux helper independently verifies the envelope against /etc/reader-deploy/public.ed25519. Never trust a public key supplied by the feed.
* These stages exchange local files in 11F. A trusted fetcher of Gitea evidence and signed manifests, CI completion event wiring, key provisioning and automatic network delivery are still gated. No untrusted path, shell command, Compose text or container arguments come from the release.
* The policy contract is in release.py. Only stable main, the fixed Reader package, linux/amd64, an exact SHA-256 digest, a full revision, a successful run and strict flags are valid. Incompatible, destructive, unknown and key-format changes must be marked manual. Additive changes require a rehearsal and backward compatibility. The signer cannot infer database compatibility from code.
* The initial installation is separate. Bootstrap requires an already healthy Reader running by digest with the matching signed manifest. It starts paused. The prior 3H.26 images predate the new idle probe. Rehearse a new compatible baseline and a complete data backup before activating the timer.

## Local system boundary

The trusted executable is intended for /usr/local/lib/reader-deploy with a root-owned wrapper for reader-deploy. The unit runs isolated Python and restricts the privileged helper to local Unix sockets. Access to the local Docker daemon is privileged. The operator must own the helper, Compose files, environment, registry configuration, lock file, state directory, backup parent and keyring. Keep /etc/reader-deploy/registry read-only with a separate pull-only identity. The runner publisher credential has no role here.

The Compose adapter only manages the reader service of news-reader under /opt/news-reader. Merge operations.override.yaml into the reviewed Reader override. Preserve LAN bindings and never apply it to news-intel. Precreate deployment/view as a root-owned directory readable and traversable by UID 10001. Only this subdirectory is mounted read-only into the container. The private state journal and backups remain inaccessible. Never install this as a workflow hook.

The example service is gated by /etc/reader-deploy/enabled. The timer waits 90 seconds on boot and five minutes after each check plus up to 30 seconds of jitter. No HTTP listener or SSH access from CI is required. The adapter has a 600-second image pull bound, 120-second Compose wait and ten 30-second observation checks. The daemon's registry DNS and connectivity require a separate rehearsal. The unit assumes Docker uses a local Unix socket.

## Operator commands after an approved installation

| Command suffix | Effect |
| --- | --- |
| status, history | Read the local journal and up to 180 days of state transitions |
| check, dry-run | Verify the local envelope and policy without pulling or switching |
| verify | Check container, app and storage, then report dependency availability |
| bootstrap | Adopt a verified running baseline once, paused |
| pause, resume | Suspend or resume periodic updates |
| poll | Process one scheduled update, or recover a pending transaction first |
| update | Explicitly process the signed release, even while the timer is paused |
| rollback | Select the locally recorded compatible predecessor and quarantine the replaced digest |

No command overrides the signature, schema policy or a failed recovery lockout. Investigate a blocked recovery before separately authorizing any repair. Review active jobs and backup storage before retrying. A failed update never silently restores an older database.

## Safety and recovery

The agent preflights available disk against current data and a 10 GiB reserve, verifies the image identity and runs the candidate read-only without networking or real mounts. The service checks activity twice around a drain marker. Existing playback leases, a 60-second pause grace period, generation work, scheduled batches and ongoing requests defer the change. Thirty minutes changes the reported state to overdue. The agent never forces playback completion or writes article states.

The marker blocks new application requests and scheduled preparation during the final switch. Health and local idle probes remain available. Queues continue to use the Reader's normal persisted positions. The agent makes no promise of seamless browser session recovery. Media generation and playback races must be exercised on Linux.

The helper takes the existing maintenance lock and persists each phase before stopping or replacing the Reader. The cold backup includes SQLite sidecars, configuration, keys and audio. Unchanged WAV files can share verified inodes between backups, never with live storage. Each copied file is hashed. The backup review list protects seven recent points plus four older weekly points. Current and three prior image digests are tracked. No automatic deletion runs. Copy protected backups off-host separately. Snapshot directories are not the legacy tar restore format. Restore only after independent integrity verification and explicit approval, with correct UID and permissions.

Automatic recovery restarts the previous compatible image against current data if the candidate fails. A reboot or process interruption triggers conservative recovery on the next invocation. If the previous image fails, the journal locks further changes and preserves evidence. Reader-only failures affect rollback. Miniflux and Studio checks report degraded status independently. Review history shows state changes and short commit IDs, never tokens, paths or per-user activity.

## Offline acceptance

From the repository root on the Windows development machine:

~~~powershell
backend\.venv\Scripts\python.exe -B -m unittest discover -s deploy/agent
backend\.venv\Scripts\python.exe -B -m unittest discover -s deploy/ci
backend\.venv\Scripts\python.exe -B -m unittest discover -s deploy/runner/tests
~~~

The tests generate ephemeral signing keys, use temporary fixture state, simulate power loss, spoof invalid manifests, drive a mocked Compose adapter and simulate the observation clock. The UI review uses frontend/deployment-review.cjs with a separate accounts-mode build path and optional screenshot directory. Its Firefox requests are intercepted.

Review before further work:

- [ ] Confirm the read-only admin panel and busy/degraded states.
- [x] Confirm rollback preserves current data and locks out repeated failures.
- [ ] Review manual-only migration policy and retention recommendations.
- [x] Authorize 11G for a disposable rootless Docker rehearsal on ubuntu-dev.
- [x] Verify registry pulls by digest, production TCP probes and privileged service boundaries.
- [ ] Measure actual client downtime, live reboot recovery and simultaneous multi-account listening.
- [x] Keep signer activation, production credentials, VPS assessment, installation, migration and public cutover behind their own gates.

## 11G isolated Linux rehearsal

Run only with explicit authorization. Stage a fresh private directory named rehearsal- followed by a random suffix. Copy agent.py, release.py, runtime.py, rehearsal.py and deploy/tests/synthetic.env there. Under context, place the container probe as probe.py, the compiled accounts bundle as dist/ and the three changed backend files (maintenance.py, multi.py and scheduling.py) in app/. Use a disposable copy because the harness adapts the staged sources in place. Never use a production configuration or mount.

Run python3 -B rehearsal.py in a transient user systemd unit with the rootless Docker socket, umask 0022, Python cryptography, Compose and Buildx. Use the preloaded Reader base pinned in rehearsal.py. The test substitutes local image IDs and unique tags for registry pulls and signs synthetic releases with a temporary key. Each project has its own private parent directory. The test removes its containers and tags on exit. Inspect the journal and backup checksums before removing the temporary staging directory. Never prune shared Docker storage.

The runner slice blocks TCP loopback, confirmed with an isolated socket test. Its firewall was left intact. The staged Uvicorn and probe use /tmp/lab.sock inside the container and the staged idle route checks for a Unix socket client. Production code still requires TCP loopback. External dependencies should report degraded while internal readiness stays healthy.

The successful run on ubuntu-dev took 3.71 s for baseline startup and 3.75 s for replacement startup. The update transaction including ten 30-second observation intervals took 308.46 s. The broken candidate failed health after 9.79 s. Recovery recreated the previous healthy image in 13.79 s. These are Compose timings, not measured end-user downtime.

Four distinct container IDs confirmed replacement. A repeat poll rejected the quarantined image. Both snapshot checksum manifests passed, SQLite integrity and sentinel rows survived, and the synthetic key and audio fixture hashes matched. No ports were published. The non-root container used a read-only root filesystem and a 512 MiB limit. Temporary files, containers and tags were removed. All four runner units stayed active and the running system service inventory matched the baseline.

## Offline verification record

344 automated cases passed locally across the backend and deployment snapshots (251), deployment agent (18), runner kit (9), CI publisher and dispatcher (14), frontend units (14) and Firefox suites (24 Reader, 8 multi-user and 6 management). The mocked guard, container-profile simulation, frontend lint, type check, builds and two read-only deployment panel checks at widths 360 and 1366 also passed. The backend emitted one Starlette test-client deprecation warning.

Existing local ports were occupied. The Firefox suites used fresh temporary copies with remapped loopback ports. The production accounts bundle used intercepted requests with synthetic reports. The five-minute observation window and failures used mocked time and Docker responses. No production signing, container replacement, network delivery, live dependency check or actual reboot was performed.
