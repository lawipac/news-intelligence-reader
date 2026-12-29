# Phase 3I deployment review

## Release candidate

Reader v3H.26, packaging 1.0.0, Linux AMD64, tag news-intelligence-reader:3h.26. The supplied candidate was assembled locally without a host Docker daemon. The base was the official Python 3.12 slim Bookworm image pinned in the Dockerfile. The application layer uses a production Vite accounts build, Python 3.12 AMD64 Linux wheels installed with uv from the frozen export with required hashes, and the Reader source. Revision metadata identifies the baseline Git commit plus a working-tree layer digest. The Dockerfile and Buildx wrappers are for subsequent builds. A separate full Buildx rebuild was not performed.

The runtime was tested using Docker Engine 28.5.1 in isolated x86-64 Alpine Linux guests with no external network interfaces. Compose configuration used the Docker Compose plugin. The network-free installation drill disabled published ports and network attachment via a temporary test override. The deployment templates retain loopback-only publication and the private application network. All accounts, databases, Miniflux responses and provider responses used for verification were synthetic.

## Checks

- [x] 251 Python tests passed including migration tamper rejection, account isolation, explicit container configuration and resuming English, Mandarin and translation stages. One upstream Starlette deprecation warning.
- [x] Ruff lint, ESLint, Vue type check, 14 frontend unit tests and the accounts production build passed.
- [x] 24 Firefox tests passed with three occupied local test ports remapped in an isolated copy. The suite covers reading, keyboard controls, audio, bilingual queues and mocked upstream state changes.
- [x] Verified the hashes of all five image layers. Inspected names for private files and models, compiled application Python sources and checked the accounts frontend badge. No Reader data, master key, local environment files or inference models were included. This is not a vulnerability scan.
- [x] Docker loaded the supplied image. Compose parsed the default project, LAN and Traefik examples. The clean installer verified the package, UID 10001 service and readiness probes in the guest.
- [x] Mock login, reuse of an encrypted account key, simulated Studio outage, translation recovery and offline cache read succeeded inside the image.
- [x] Snapshot export, restoration, container replacement, backup and rollback checks passed. The operator upgrade drill used another tag of the same image. No previous Reader Docker release exists for cross-version migration testing.
- [x] Docker daemon restart passed. A separate guest with a persistent virtual disk passed a full OS reboot with the same running container identity and matching account SQLite and master key checksums.
- [x] Four-hour unattended Linux container run passed. Across 14,400 seconds, 1,431 cycles made 7,155 requests to the frontend, readiness, health and two protected endpoints. Each cycle required the expected success or authentication response. Reader process RSS rose from 74,664 KiB to a peak of 74,892 KiB and ended at 74,892 KiB. The synthetic state remained at 49,152 bytes. The final replacement and rollback checks passed and the guest exited successfully. This is an application availability test. Mocked playback and provider recovery were tested separately.

## Owner review gates

- [ ] Review the deployment settings and choose the actual Traefik integration and private access policy. Confirm the Miniflux release, internal alias, stable account identity and existing API clients.
- [ ] Review resource limits and backup capacity on the intended host. Emulated timing is unsuitable for sizing production throughput.
- [ ] Verify approved connectivity to the AI PC, then privately validate real accounts and cached media after a separately authorized migration. No VPS, live services or Windows production data were used in these trials.
- [ ] Require explicit approval for live migration, proxy cutover and remote release publication. Phase 4A remains on hold.

## 3I.12A · Kit 1.0.1

The unchanged v3H.26 image retains the earlier test record. In a disconnected Linux guest, Docker Compose v2.40.3 passed tests/network.sh using synthetic projects. Reader review and production origins rendered successfully. The review, private overlay and SSH-only variants kept three, two and one upstream bindings respectively. Only Miniflux joined the Reader network in the upstream project. The default network, pgdata name and original BASE_URL survived the merge with a mock worker. These checks validate configuration only. Proxy routing, address availability, firewall policy and real data migration remain untested.
