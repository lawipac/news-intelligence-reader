# Phase 3G · Multi-user Reader · v3G.16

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

Stop the preview before the Firefox suite so the disposable server can bind to 8093. Use the environment variables above.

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

Keep the existing provider configuration and live interactive gates. The root .env selects READER_MULTI_ACCOUNTS=3:dev,4:dev2 and READER_ACCOUNT_SECRET_DIR pointing to a private absolute directory outside Git. The active configuration omits the old shared password hash and shared Miniflux token. The live adapter checks both account IDs and names. It uses bounded requests and serializes authentication per account. Only a fresh password login can provision a missing key. The administration directory is read-only.

From the repository root with the listener stopped, use the locked backend environment and installed frontend dependencies.

```powershell
Set-Location frontend
npm.cmd run build -- --mode accounts --outDir ../.tools/dist316
Set-Location ../backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Check /api/health for version 3G.16 and synthetic false. Use the exact 127.0.0.1 host. Keep this installation loopback-only. It has no public TLS configuration.

Dev uses its original local stores in place. Dev2 has a private workspace with separate history. Back up data/multi and the external secrets/master.v1 together with restricted access. Never replace a missing key with a new one for an existing registry. The activation backup under the protected Reader directory contains the previous .env, SQLite snapshots, recordings and comparison manifest. For rollback stop the listener, preserve the current data and key, restore the protected previous .env and restart with the retained single-user frontend/dist build. Restore data snapshots only if necessary after accounting for subsequent changes. Leave the multi-user registry intact. Subscription management and Phase 4 remain pending separate approval.
