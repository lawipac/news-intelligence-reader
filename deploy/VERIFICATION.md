# Deployment verification

## Phase 3K production verification

On 2 January 2027 (Sydney), Gitea Actions run 24 built Reader v3K.16 from `7ac4a792d8642a54807ca356f5da96a41c313a0a`. Both Git remotes matched. The signing service and the running container agreed on image digest `sha256:31eab804a71a624a61f10310ec96ff623f6480051ef2b2e57df3aa15d8d1ede5`.

- The agent deferred twice while the Reader was busy. Once idle, it backed up the stopped Reader, replaced the container and completed the five-minute observation with zero unexpected restarts.
- The Reader, Miniflux, English Voice Studio, Translation Studio and Mandarin Voice Studio passed health checks. Automatic updates remained enabled.
- Both Traefik paths returned HTTP 200 for health and HTTP 403 for an ineligible address. The public browser displayed `v3K.16 · 7ac4a79`. [Registration checks](../docs/REGISTRATION.md#live-verification) distinguish the private signup trials from public enforcement checks.
- The SQLite integrity check passed. All seven Miniflux accounts remained. All three existing Reader records matched except for the routine `checked` timestamp. Six credential files and 3,581 WAV recordings matched the stopped-service backup byte for byte.

## Phase 3I completed · Deployment verification

## Live verification · 30 December 2026 (Sydney)

The public cutover used Reader v3H.26 at revision `6f24500`. The application version is independent of the deployment phase. These checks used live infrastructure. The earlier synthetic trials below have a separate scope.

- [x] **Release and recovery.** The [agent record](agent/README.md) covers the verified private update and rollback between runs 10 and 11. The pre-cutover Reader export verified 739 files including 718 WAVs and 20 SQLite databases. The isolated restore decrypted saved credentials without network access. The PostgreSQL 17 restore had 14 public tables and no invalid indexes. Verified 765 News backup files and 37 www files against their manifests.
- [x] **Ingress.** All four authoritative DNS servers, Google and Cloudflare returned the eg-au A and AAAA records. Both HTTPS paths reached the same Reader via Netmaker. Traefik recorded the original IPv6 client address. The upstream returned 403 before activation. After activation the HTML and JavaScript returned 200, certificates validated and Chrome rendered the sign-in form on each address. LAN IPv4 returned 200. The old review origin returned 403.
- [x] **Privacy.** Both public paths returned 401 for anonymous `/api/admin/users` and 404 for `/v1/me` and `/api/deployment/idle`. The private Miniflux health endpoint returned 200 over authorized IPv4 and IPv6 and 403 from eg-au's external IPv6. Native port 8086 remains reachable on private interfaces outside Traefik.
- [x] **Authenticated browser.** Signed in as dev over public IPv4 and opened Profile and security for account 3 without saving. Confirmed a Mandarin title and excerpt on an already-read entry. Browser playback advanced from English (9.75 s clip) to Mandarin (10.925 s clip). Paused after Mandarin started and signed out. All 30 compared IDs, read states and star flags matched. This exercised playback and existing translations, without a fresh inference benchmark, full listening review or account edits.
- [x] **Service continuity.** Only the Reader was recreated for cutover. Its image, storage and secrets were retained. Miniflux and PostgreSQL start times were unchanged. Readiness, all three Studio health checks and Miniflux passed. Both listeners and the receive and deploy timers remained active.

### Operational follow-up

- [ ] Recheck the LAN resolver after its old AAAA expires. Public resolver tests bypassed this cache. The physical WAN IPv4 hairpin test timed out and is separate from public eg-au ingress.
- [ ] Verify recovery after a real host reboot in an approved maintenance window. A guest reboot and enabled production units do not establish live reboot recovery.
- [ ] Run an image vulnerability scan and review direct private port access and the Netmaker-only Traefik dashboard separately.

## Historical offline trials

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

## Original review gates

- [x] Select Traefik integration, private access policy and stable Miniflux identity.
- [x] Review resource limits and backup capacity on the intended host. Emulated timing is unsuitable for sizing production throughput.
- [x] Verify approved connectivity to the AI PC, then privately validate real accounts and cached media after a separately authorized migration. See live results above.
- [x] Require explicit approval for live migration, proxy cutover and remote release publication. Phase 4A remains on hold.

## 3I.12A · Kit 1.0.1

The unchanged v3H.26 image retains the earlier test record. In a disconnected Linux guest, Docker Compose v2.40.3 passed tests/network.sh using synthetic projects. Reader review and production origins rendered successfully. The review, private overlay and SSH-only variants kept three, two and one upstream bindings respectively. Only Miniflux joined the Reader network in the upstream project. The default network, pgdata name and original BASE_URL survived the merge with a mock worker. These checks validate configuration only. Live verification followed in 3I.12D and 3I.13.
