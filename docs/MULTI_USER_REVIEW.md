# Phase 3G · Multi-user Reader · v3G.17

The synthetic review on port 8093 runs separately from the [live Reader](#live-activation-and-recovery) on port 8080. It uses the existing reading and media components with a mock Miniflux 2.3.5 account service, disposable feed data, canned translations and silent 24 kHz WAVs. It never loads the Reader's .env. Only the local browser talks to a listening server. Provider requests use injected HTTPX mock transports. Do not enter real credentials.

## Review the interface

Open [the isolated Reader](http://127.0.0.1:8093/). Use the shared **synthetic** password `reader-demo` with any of these names.

| Account | Role | What to try |
| --- | --- | --- |
| alice | Administrator | From the account menu, open Administration. Review the read-only directory and aggregate storage and processing information. |
| bob | Standard | Verify the administration entry is absent. Try opening /admin directly. |
| charlie | Standard | Compare the same article and queue with Bob's. |

Use different browser profiles or a private window for simultaneous accounts. Tabs in one profile share a session. The device list represents sessions, so a second browser profile can act as another device. Persistent accounts, files and sessions for this preview are under the ignored .tools/review-3g directory. Temporary test instances never use that directory.

### Owner checklist · 3G.13 accepted

- [x] Sign in, reveal and hide the synthetic password, and try a wrong password.
- [x] Compare the account menu and directory as Alice and Bob. Unused accounts should have no Reader credentials until first login.
- [x] Star and mark a synthetic article as read. Change the language and speed. Sign out, sign in as a different user and check the same article, settings and queue.
- [x] Prepare missing bilingual recordings. Check the preparation list and pronunciation preview rules on each account. Audio is silent by design.
- [x] Use Play All. Stop retains the queue and × clears it for the current account.
- [x] Start playback in another profile for the same account. Check that the first player pauses. A different user's player should continue.
- [x] Check Connected devices, disconnect a session and try Sign out all devices. Remember me survives a server restart while the session remains valid.
- [x] Check a phone-sized layout and keyboard navigation.

## Run locally

Use the repository root and an existing offline Python 3.12 environment with the backend dependencies. The extra preview dependency is listed in [requirements-review.txt](../backend/requirements-review.txt). The development machine uses an isolated copy of the locally available cryptography package under .tools/3g-libs. No dependency download is part of this procedure. The normal Reader environment and bundle are separate.

~~~powershell
$env:PYTHONPATH = "$PWD\.tools\3g-libs;$PWD\backend"
$env:Path = "$PWD\backend\.venv\Scripts;$env:Path"
Push-Location frontend
npm.cmd run build -- --mode multi --outDir ../.tools/dist3g
Pop-Location
backend\.venv\Scripts\python.exe backend\sample_accounts.py
~~~

Stop this foreground preview with Ctrl+C. Leave port 8080 and its data untouched. A background preview must be stopped by identifying the process running sample_accounts.py on 8093. Restarting the preview with the same directory retains the synthetic data. The preview refuses an unmarked, nonempty directory.

### Automated checks

The Firefox suite uses a disposable server on 8197, separate from the preview on 8093. Use the environment variables above.

~~~powershell
Push-Location backend
.venv\Scripts\ruff.exe check --no-cache
.venv\Scripts\python.exe -m pytest -p no:cacheprovider --disable-socket -q
.venv\Scripts\python.exe multi_endurance.py
Pop-Location
Push-Location frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test:unit
npm.cmd run build -- --mode multi --outDir ../.tools/dist317-test
node_modules\.bin\playwright.cmd test --config playwright.multi.ts
Pop-Location
~~~

The normal UI regression suite requires its own non-multi build. Use a disposable checkout with remapped fixture ports if the existing test ports are occupied. Never point the test client at a running development Reader.

## Implementation and boundaries

- **3G.1–2** The approved design uses Miniflux username and password authentication, the current user's identity, and per-user application keys. The public [2.3.5 key handlers](https://github.com/miniflux/v2/blob/2.3.5/internal/api/api_key_handlers.go) and [user handlers](https://github.com/miniflux/v2/blob/2.3.5/internal/api/user_handlers.go) informed the mock contract. Live results are recorded below.
- **3G.3–4** Authenticate first, check admission, verify a stored key, recover a case-insensitive reader-app match or create once. Reconcile uncertain creation by listing keys before any later attempt. Verify the user ID before saving. The Reader stores AES-GCM ciphertext with application, instance, account and key ID binding and an external versioned key. The mock upstream stores its own generated synthetic tokens separately to simulate key retrieval. A revoked credential requires a fresh login. Passwords are never persisted by the Reader.
- **3G.5** One fixed synthetic instance per registry. Sessions are random, hashed in SQLite, and expire after 12 hours or 30 days. The username is display data. Authorization derives from the numeric ID. Ordinary verification is cached for up to 15 minutes. Directory access checks the role afresh. Allowlist tests run before provisioning. The loopback-only cookie uses HttpOnly and SameSite Strict. Writes require an exact origin and a Reader header. A per-session device identifier prevents stale pages acting as a different account.
- **3G.6–7** Each account has its own random workspace, activity, queue, clips, translations and schedules. Display and playback preferences, pronunciation preview rules and ratings follow the account. Volume stays device-local. The playback lease is account-bound with a four-second check and a 20-second timeout. Session revocation is enforced on the next request. Signing out does not erase account data.
- **3G.8** A shared, non-preemptive processing lane gives foreground requests priority, rotates between accounts at equal priority and ages waiting work. Cache hits bypass generation. The preview limits each account to 10 GB audio, 1 GB translation database with a safety margin, 500 queued articles and one running batch. Existing active recordings are protected under storage pressure. Explicitly enabled persistent preparation is independent of device sessions.
- **3G.9–10** A separate multi-mode Vite build provides sign-in, device controls and an administrator dashboard at /admin. It exposes only a filtered directory and aggregate usage. Account changes, user deletion and subscription management are reserved for Phase 3H.
- **3G.11** The copy-only migration rehearsal constructs a stopped legacy-format fixture for synthetic ID 3. It checks SQLite integrity, row counts and file hashes, repeats the import, restores a backup into a fresh tree and opens the copies with the account-scoped Reader. The fixture includes two WAVs, a translation, activity, a schedule, preferences and a saved queue. The real library, browser preferences, credentials and databases were not migrated.
- **3G.12** The real-time harness uses an in-process ASGI client with socket connections blocked, ten accounts, three device sessions each, three initial preparation batches and five concurrent alternating English/Mandarin media downloads per cycle. It checks overlapping article IDs, alternating star states, session ownership and denial of another account's clip. The separate short Firefox tests measure actual player advancement. The four-hour harness does not measure hardware inference or four hours of continuous browser playback.

## Verification record

The four-hour run on 27 December 2026 finished successfully in 14,400.22 seconds. Across 478 cycles it delivered 2,390 simulated audio downloads and denied all 2,390 cross-account clip requests. Thirty sessions across ten accounts remained valid. The three initial bilingual batches each produced at least two recordings. This run exercised the in-process backend. Later preview changes to preferences, mock links, account and administration screens were covered by the shorter regression suites.

207 backend tests with sockets disabled, 12 frontend unit tests, 24 existing Firefox cases and six multi-user Firefox scenarios passed. The existing Starlette TestClient deprecation warning remains. Ruff, ESLint, TypeScript and both builds passed. One 500-lookup cached registry measurement had a P95 of 0.041 ms on this PC, excluding the browser and network. Five Firefox players advanced concurrently during three synthetic bilingual preparations. Same-account takeover, session revocation, cross-account settings, mobile sign-in and administrator visibility were tested separately.

## Live activation and recovery

- **3G.13** Owner accepted the synthetic interface and workflow.
- **3G.14** On Miniflux 2.3.5, dev ID 3 authenticated as administrator. Verified creation, reuse and recovery of reader-app with 11 GETs and one POST. Recovery reused the upstream key without deleting it.
- **3G.15** Created dev2 ID 4 as a standard user and provisioned its own key. The controlled run used 19 GETs and two POSTs after five preliminary reads. Dev could look up dev2 (200). The reverse lookup was forbidden (403) and dev2 could not fetch a dev article (404). Libraries held 112 and zero articles respectively.
- **3G.16** The final offline suite passed 212 tests with sockets disabled. The daily quota regression now uses two same-day timestamps even near midnight. The 30-day browser timeout is scheduled in bounded intervals.
- On the activated loopback server both accounts passed login, identity, session, categories, counts, article listing and cache checks. Dev saw 113 articles and 150 clips. Dev2 saw zero of each. The admin page and directory returned 200 for dev and 403 for dev2. The directory contained only the two approved accounts. A mismatched device returned 401. Both test sessions returned 401 after logout. No live article state writes or media generation were used in this check.
- All three existing batches were complete before switching. SQLite integrity checks passed. After verification, hashes matched for 150 WAVs, 150 clip rows, 111 translation versions, 22 activity rows and the schedule settings. The listening and preference tables were empty before and after. Legacy browser settings stay in the browser and may need reselection per account.

### Restart the installed Reader

Use the accounts build below for v3G.17. Keep the synthetic preview and automated checks separate from this listener.

Keep the existing provider configuration and live interactive gates. The root .env selects READER_MULTI_ACCOUNTS=3:dev,4:dev2 and READER_ACCOUNT_SECRET_DIR pointing to a private absolute directory outside Git. The active configuration omits the old shared password hash and shared Miniflux token. The live adapter checks both account IDs and names. It uses bounded requests and serializes authentication per account. Only a fresh password login can provision a missing key. The administration directory is read-only.

From the repository root with the listener stopped, use the locked backend environment and installed frontend dependencies.

```powershell
Set-Location frontend
npm.cmd run build -- --mode accounts --outDir ../.tools/dist317
Set-Location ../backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Check /api/health for version 3G.17 and synthetic false. Use the exact 127.0.0.1 host. Keep this installation loopback-only. It has no public TLS configuration.

Dev uses its original local stores in place. Dev2 has a private workspace with separate history. Back up data/multi and the external secrets/master.v1 together with restricted access. Never replace a missing key with a new one for an existing registry. The initial 3G.16 activation backup under the protected Reader directory contains the previous .env, SQLite snapshots, recordings and comparison manifest. For rollback to single-user mode from 3G.16, stop the listener, preserve the current data and key, restore the protected previous .env and restart with the retained single-user frontend/dist build. Restore data snapshots only if necessary after accounting for subsequent changes. Leave the multi-user registry intact. Subscription management and Phase 4 remain pending separate approval.

## Offline performance review

Phase 3G.17.1–6 used seven new temporary registries per build. Each synthetic upstream request incurred 100 ms of artificial delay. The ASGI harness timed local HTTP requests through the production account adapter with injected mock transports and sockets blocked. The baseline was cbc1078. Times are medians in milliseconds. The final column shows the slowest candidate run of seven.

| Operation | Upstream calls before → after | v3G.16 | v3G.17 | Candidate max |
| --- | --- | ---: | ---: | ---: |
| First authentication including provisioning | 4 → 4 | 450.8 | 451.9 | 459.3 |
| First login through connection readiness | 6 → 5 | 672.6 | 568.1 | 569.7 |
| Returning authentication | 2 → 2 | 214.7 | 214.2 | 219.9 |
| Returning login through connection readiness | 4 → 2 | 435.2 | 216.6 | 222.4 |
| Open Administration from Reader | 4 → 3 | 419.3 | 208.4 | 210.5 |
| Repeat within 30 seconds | 4 → 1 | 419.6 | 107.8 | 110.0 |
| Manual directory refresh | 3 → 3 | 311.3 | 208.6 | 211.4 |
| Local session check | 0 → 0 | 1.3 | 1.5 | 3.3 |

Login totals include authentication, one session check and the connection endpoint. They exclude article loading, browser rendering, real password hashing, DNS, TCP and TLS. Mock timings cannot establish the actual key creation cost or the connection pool benefit. The administrative comparison models the old document navigation and the new in-app route. Direct URL access still checks the role before serving HTML.

The Reader verifies keys before granting access. It reuses unchanged encrypted credentials and session identity. The connection view caches a validated build for one hour per account. Manual refresh checks identity and version. Write and unattended verification retain their own checks. The bounded account connection pool strips cookies. Account-specific article clients stay separate.

The initial candidate checked administrator status afresh before using cached user details and fetched the two permitted identities concurrently on a miss. Storage totals expire after 15 seconds. Device counts remain current. Refresh bypasses both caches. Administration preserves the mounted player, reading position and browser history. Login and administration show pending states. Successful account responses include Server-Timing durations with fixed names and no credentials.

To reproduce the candidate measurements from backend, run `.venv\Scripts\python.exe -m pytest tests/bench_accounts.py --disable-socket -p no:cacheprovider -q -s`. The benchmark runs separately from the standard offline test suite. The existing Reader and its credentials are unnecessary. The live follow-up is below.

Offline validation passed 213 backend tests with sockets disabled, 12 frontend unit tests, seven multi-user Firefox scenarios and 24 legacy Firefox scenarios. Ruff, ESLint, TypeScript and all three builds passed. The existing Starlette TestClient deprecation warning remains.

## Connection fallback and live benchmarks

3G.17.7 uncovered a 4,052 ms first Administration request. A trace showed that the second parallel user lookup opened another connection, spending 4,004 ms in TCP setup. Diagnostics on the configured HTTPS hostname returned IPv6 first. DNS took 5.8 ms, IPv6 TCP timed out at 4,004 ms, IPv4 TCP succeeded in 0.6 ms and verified TLS took 8.4 ms. The underlying IPv6 reachability issue remains outside this change.

3G.17.7A uses HTTPX's asynchronous AnyIO transport with a persistent account pool and a 250 ms stagger between address attempts. Only connection attempts race. Authentication headers are request-specific, cookies are stripped and TLS retains the original hostname. The version check reuses the pool. The two-account directory takes the administrator identity from its fresh role check and requests only the other allowed user. No additional connection was needed during the measured directory load.

Before the live rerun, 214 backend tests passed with external sockets disabled, including simulated IPv6 delay and cancellation. Ruff and the offline dependency lock check passed. Seven simulated runs with 100 ms per upstream request gave median directory times of 206.4 ms on first open and 105.9 ms on repeat.

| Live operation in milliseconds | v3G.16 rerun | Corrected candidate |
| --- | ---: | ---: |
| First dev key recovery through connection readiness | 4501.9 | 467.4 |
| First Administration open after login | 68.7 | 16.0 |
| Repeat Administration | 23.7 | 9.6 |
| Manual refresh | 13.8 | 13.2 |
| Returning dev login through connection readiness | 75.7 | 66.8 |
| dev2 recovery with warm account pool | 463.1 | 186.9 |
| Returning dev2 login through connection readiness | 75.7 | 68.8 |

Cold operations are single observations. Repeated operations are medians of three. The candidate's first TCP connection took 254.8 ms and TLS took 5.6 ms. The in-process Reader harness used real Miniflux responses and temporary isolated workspaces. It excludes browser rendering and article loading. Both accounts recovered their original reader-app key and both administrator routes denied dev2. The rerun allowed 96 upstream GETs and no writes. New key creation was not exercised. Temporary sessions and workspaces were removed. Network settings and the running service were left unchanged. These benchmarks preceded activation.

## Activation checks

Phase 3G.17.8 completed on loopback port 8080. The served JavaScript bundle and health endpoint both identified v3G.17. All three existing preparation batches were complete before the restart.

- [x] Both accounts passed login, connection, session, category, count, article and audio cache checks. Dev saw 113 articles and 148 recordings. Dev2 saw zero of each.
- [x] Dev received 200 for the administrator page and directory. The directory contained only dev and dev2. Dev2 received 403 for both routes. A mismatched device received 401. Both verification sessions were invalid after logout.
- [x] A protected backup was taken immediately before switching. After verification, configuration, master key, account IDs, workspace mappings, encrypted credentials, account settings, 148 WAVs and clip rows, 113 translation versions, 22 activity rows, one listening state and one schedule configuration matched. SQLite integrity checks passed.
- [x] The single activation samples from login through connection readiness took 337.7 ms for dev on the first connection and 63.8 ms for dev2 with a warm pool. The dev directory API took 10.5 ms cached and 11.6 ms on manual refresh. These checks exclude browser rendering. No article mutations or key creation were requested.

For a v3G.17 rollback, stop the listener and preserve the current data and external key. Use the v3G.16 code at cbc1078 with its matching dist316 accounts build and existing multi-user configuration. No schema downgrade is needed. The protected backup317 snapshot is for recovery only. Avoid overwriting subsequent user activity.

## Narration and playback follow-up · v3G.17

The Reader defaults to Alice UK. Existing saved preferences override the default. Kokoro Voice Studio on port 8880 already has the [sterling patch](kokoro-sterling.patch). For a matching unpatched standalone Studio checkout, run the following in its root with the Reader repository alongside it. Check for a clean application before applying. Skip this on an already patched installation.

~~~powershell
git apply --check --ignore-space-change ../news-intelligence-reader/docs/kokoro-sterling.patch
git apply --ignore-space-change ../news-intelligence-reader/docs/kokoro-sterling.patch
~~~

Restart Studio after applying the patch. Regenerate only recordings that need corrected speech. Existing cached narration stays intact until replaced. The targeted Studio suite passed 27 checks. The live replacement matched the preview identity, Alice voice and WAV checksum. Listening confirmed the billion pronunciation.

For playback completion, queue snapshots now retain the contiguous played duration and completed languages. Older snapshots default to no verified coverage. Interactive playback uses the existing confirmed read operation and keeps the article visible until refresh. Read-only and verification modes do not automatically write. Only synthetic playback was used to test article mutations.

The final Reader checks passed 214 backend tests, 13 frontend unit tests and eight multi-user Firefox scenarios. The deployed bundle matched the build. The pre-switch and post-switch checks matched all 156 active recordings (113 English and 43 Mandarin), 115 translation versions, 22 activity records, both account credentials and the active session. Before the switch the previous instance cleared the saved queue and 94 inactive clips. The earlier protected backup retained them.
