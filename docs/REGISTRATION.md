# Phase 3K completed · Restricted registration

## Live verification

On 2 January 2027 (Sydney), [the production Reader](https://news.lawipac.com) displayed v3K.16 and the **Create account** button. Both ingress routes reported registration open for `lawipac.com` only, with trial mode off. An outside-domain submission returned HTTP 403 and a clear eligibility message. IPv4 and IPv6 returned the same policy. No extra account or OTP was needed for this production check.

The private 3K.15F and 3K.15H trials established inbox delivery, OTP consumption, standard account creation and automatic login. The second trial also verified automatic article arrival. An unknown mailbox failed delivery without leaving a challenge or account. The trial then succeeded with a valid mailbox.

The release snapshot passed 321 backend and deployment tests, 14 frontend unit tests and eight browser scenarios. The browser tests covered administrator controls, empty and starter libraries, and a rejected queue save followed by a successful retry. See [deployment and preservation checks](../deploy/VERIFICATION.md#phase-3k-production-verification).

## 3K.16 · Restricted site registration

The portable Compose configuration defaults to closed. On News the site override sets `READER_REGISTRATION_ENABLED=true`, `READER_REGISTRATION_DOMAIN=lawipac.com`, the provisioner ID, trusted direct peer and starter checksum described below. Omit the trial email entirely. Other domains, subdomains, ambiguous scopes and missing settings fail closed. The first domain startup seeds an open policy. An administrator can close or reopen registration with password confirmation. This invalidates pending challenges. Restarts preserve that choice.

The private 3K.15H trial returned 204 for one initial refresh. All seven categories and 19 feed mappings matched. The first 30 articles appeared automatically after 845 ms, with 343 unread at verification. The trial blocked listening writes. A rejected clear now leaves the audio bar closed and offers a separate save retry.

To stop new signups, close registration in administration. To remove the routes, restore the previous override and recreate only the Reader container. Preserve the SQLite store, approved OPML and private keys. Existing Miniflux users remain independent of the signup switch.

## 3K.15G · First articles

After a successful starter import and session commit, the Reader sends one `PUT /v1/feeds/refresh` with the new user's personal key. Miniflux 2.3.5 queues eligible feeds subject to scheduling and per-host limits. A 204 acknowledges the request. It does not guarantee that all feeds are due or that articles have arrived. A timeout or rejection leaves the account usable and displays an unconfirmed refresh message. There is no automatic repeat of the PUT.

Only the signup session receives the welcome status. The server keeps that hint in memory for five minutes. While Unread is empty and visible, the Reader checks for articles every five seconds for up to one minute. Articles replace the welcome automatically. After a minute the message suggests refreshing the view later. Changing the article filter stops the checks. Accounts created without starters and existing users retain the ordinary empty view.

The v3K.15 candidate passed offline tests for delayed arrivals, unconfirmed refresh, empty libraries, replay and session isolation. No live refresh was issued in 3K.15G. Registration remained closed during that stage.

## 3K.15F · Completed private trial

A temporary Reader with an isolated session store and SSH-only access accepted one invited mailbox. The operator opened that private trial directly. The recipient confirmed OTP delivery and automatic sign-in. Miniflux reported a standard user, seven matching categories and all 19 expected feed URL/category pairs with no disabled feeds or reported errors. The initial article list was empty. The trial was removed and the production registration endpoint returned 404.

## 3K.15D–E · Offline integration

Compose keeps `READER_REGISTRATION_ENABLED=false`. The container omits registration routes and the signup control. Ordinary sign-in still works with incomplete trial settings.

The private trial used one exact `READER_REGISTRATION_TRIAL_EMAIL` at lawipac.com, trusted direct proxy addresses in `READER_REGISTRATION_PROXIES`, the expected `READER_PROVISIONER_ID` and a reviewed `/data/multi/starter-v1.opml` matching `READER_STARTER_SHA256`. Keep `provisioner.key`, `smtp.password` and `registration.v1` in the private /keys mount with owner-only access to those files. The OTP proof lives in /data/multi/accounts.sqlite. The Reader stores no plaintext OTP in SQLite.

With the trial configured, an administrator must open it after reauthentication. The Reader sends the code by authenticated STARTTLS and binds verification to the requesting browser. After verification it checks the provisioner identity and creates a standard account. The new user's credentials handle personal API key setup and optional starter import. Retry checks existing state before adding missing subscriptions. The starter contains categories and feed addresses only. Closing the trial stops new registrations. Keep the deployment switch off outside approved testing.

Offline checks cover closed and incomplete startup, admin controls, invited signup, OTP replay, delivery failure, interrupted provisioning and partial imports. For live acceptance, obtain approval for the recipient and deployment first. Verify delivery, standard privileges, personal sign-in, the seven categories and 19 subscriptions, then close the trial and confirm existing sign-in still works.

## Scope through 3K.13

The review runs on [loopback port 8109](http://127.0.0.1:8109). It uses a synthetic Miniflux instance, silent audio, synthetic translations and an in-memory mail sink. The mock inbox is unavailable on the deployed site. No live account, template, email credential or DNS setting is needed. Never enter a real password here.

### Interface checklist

1. Select **Create account**. Try an address at gmail.com, hotmail.com or a subdomain of lawipac.com. Check for an explicit domain restriction before any message is generated.
2. Use a new fictional address such as river@lawipac.com. Select **Open mock inbox**. Copy the six digits into the verification field. Check the wrong-code feedback and the resend countdown.
3. Enter matching test passwords of at least 15 characters and at most 72 UTF-8 bytes. Leave recommended subscriptions selected. Verify automatic sign-in, the local part in the account menu, seven categories and 14 synthetic subscriptions. No historical articles, stars, AI assets or read states are copied. The mock has no feed poller, so the initial list remains empty.
4. Sign out and sign back in using the full email address. Repeat registration with a different address and clear the subscriptions checkbox. This leaves Miniflux's default category without subscriptions.
5. Sign in as the synthetic administrator **alice** with **reader-demo**. Open [Administration](http://127.0.0.1:8109/admin) and expand Registration. Preview the current snapshot, capture another sample library or edit synthetic OPML. Expand categories to inspect the feeds. Export, publish, and restore an older version by publishing its preview as a new version. Confirm existing users are unaffected.
6. Send a mock delivery test. Review activity, change the allowed domains or close registration. Saving cancels outstanding challenges. Existing accounts can still log in. Reopen registration for further tests. A standard account such as **bob** has no admin access.

## Storage and recovery

- Review data persists under `.tools/review3k`. Only the review launcher uses it. It must be empty on first use or carry the dedicated synthetic marker.
- The Reader stores a challenge handle hash, keyed recipient fingerprint, HMAC-SHA256 proof bound to the random browser handle, attempt count, expiry, verified time and template version in `accounts.sqlite` table `registration_challenges`. The separate 32-byte key is in `secrets/registration.v1`. Keep it private. A missing key prevents registration from opening. Existing sign-in remains available.
- The plaintext code exists in the synthetic email in process memory. Only the browser with the matching HttpOnly, SameSite=Strict challenge cookie can open that message. Restarting loses mock mail. A previously copied unexpired code can still be used. Resend replaces the challenge. Expired codes are rejected on access and swept every minute.
- Six digits, 10 minutes, five guesses, 60 seconds between sends, five sends per address and 20 per source per rolling hour. Delivery errors count toward throttling. Verification removes the proof and rotates the handle into a single-use 15-minute grant. Rate records expire after one hour and event history after 90 days.
- After verification and password submission, `registration_accounts` records the normalized email, origin, verification time, creation time, Miniflux ID, pinned template version and setup state. Miniflux owns passwords. The separate synthetic fixture stores Argon2 password hashes. Reader keeps the existing encrypted reader-app key and session mechanism.
- State advances from EMAIL_VERIFIED through CREATING, ACCOUNT_CREATED, API_KEY_READY and optionally SUBSCRIPTIONS_PENDING to READY. On a lost acknowledgement, retry with the same password. A matching identity and password are required before resuming. Existing and suspended accounts are protected. Only missing subscriptions are imported. No automatic account deletion or password reset.
- Administrative activity uses event names, timestamps and numeric IDs. The review accepts only the direct loopback peer. Proxy parsing is unit tested with synthetic addresses only. Live ingress trust remains unconfigured.

## Offline compatibility and packaging

The local Miniflux 2.3.5 source at faecfa2f permits email-style usernames with letters, digits, underscore, hyphen, period and @. The review uses lowercase ASCII, an exact domain list and the Reader's 128-character limit. Plus aliases are rejected. The normal Miniflux account path creates an initial All category. The starter installer reuses or renames it, creates missing categories, imports sanitized OPML via POST /v1/import and reads back feed-to-category assignments. OPML import creates subscriptions without fetching publishers during signup. The offline review uses a snapshot from synthetic Alice. Production uses a separately approved and checksum-verified OPML file. There is no template user. Only category names, titles and public HTTPS feed URLs survive export. No custom headers, credentials, scripts, cookies or article records are accepted as settings.

The registration launchers and inbox are outside backend/app, which both runtime Dockerfiles copy. The accounts frontend build omits the review components. The review cannot mount with a live registry, a public origin or another review mode. The synthetic launcher defaults the master switch on. Set READER_REGISTRATION_ENABLED=false to force it closed. The portable deployment defaults to closed. The production override and administrator controls are described above. The SMTP protocol has injected test clients for verified STARTTLS on 587 or implicit TLS on 465. No SMTP client is connected here.

### Local commands

From the project root with dependencies already installed, build and start the review using PowerShell.

```powershell
Set-Location frontend
npm.cmd run build -- --mode registration --outDir ../.tools/dist3k
Set-Location ../backend
.\.venv\Scripts\python.exe -B sample_registration.py
```

The synthetic browser tests use a separate temporary server on loopback port 18109. The accounts browser tests intercept requests. The endurance harness uses its own temporary directory and denies network access.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -B -m pytest -q tests ../deploy/tests
.\.venv\Scripts\python.exe -B endurance_registration.py --seconds 7200 --interval 15
Set-Location ../frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test:unit
npm.cmd run build -- --mode registration --outDir ../.tools/dist3k-test
.\node_modules\.bin\playwright.cmd test --config playwright.registration.ts
npm.cmd run build -- --mode accounts --outDir ../.tools/3k15e-site
.\node_modules\.bin\playwright.cmd test --config playwright.trial.ts
```

Rollback for this review consists of stopping only the loopback preview. Preserve its separate folder if you want to reuse synthetic accounts. No production migration or rollback is needed.

## Historical offline verification

Both wall-clock endurance runs passed. The initial run completed 354 synthetic accounts in 7,200.015 seconds. The updated registration engine completed 468 in 7,200 seconds, including 351 starter libraries and 117 empty libraries. It exercised 94 simulated delivery outages, 117 lost creation responses and 117 partial imports. The harness closed and reopened the stores during recovery, checked identity and zero copied articles for every account, and passed SQLite integrity checks on both stores. The runs used temporary databases independent of the review server.

Offline results include 393 Python tests across backend and deployment tests, 14 frontend unit tests and three Edge workflows. Lint, type checking, registration and accounts builds passed. The Docker CLI is unavailable on this Windows host. Image execution and live routing were verified later on News.

## 3K.14 · Controlled SMTP verification

The owner approved the interface and confirmed inbox delivery of the test message and OTP. The isolated probe used authenticated STARTTLS on port 587 and a single designated recipient outside the registration domain. The local verifier accepted the code on the first attempt before expiration. The audit recorded email verification with zero remaining challenges and zero accounts. The review allowlist remained restricted to lawipac.com. No Miniflux connection was made. Live expiry and failed attempts were not exercised in this delivery test.

Never enable the mock inbox or the one-recipient SMTP probe on a live host.

## 3K.15A.1 · Public feed selectors

The saved starter OPML passed offline validation and export/reimport with all seven categories and 19 unique subscriptions. Every title, feed URL and category assignment matched. The approved snapshot remains outside Git and was installed privately on News.

Starter capture and import accept four exact public HTTPS URLs with query strings in `backend/app/starter.py`. They select two iTnews categories, FT RSS and The Register security feed. Any change to their hosts, paths or parameters requires a fresh review. Extra parameters, credentials and fragments are rejected. General subscription validation and ordinary OPML import retain their existing restrictions. This check does not establish publisher availability or live Miniflux acceptance.
