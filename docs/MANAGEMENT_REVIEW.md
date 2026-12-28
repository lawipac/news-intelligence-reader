# Phase 3H · subscription and account review

## Permanent activation

**Completed 28 December 2026.** [v3H.25](http://127.0.0.1:8080/) runs on loopback. The active configuration is `READER_MULTI_ACCOUNTS=all`. This does not change the network binding, publish a service or configure a Windows startup task. The existing Miniflux origin, interactive flags, external credential store and local studio configuration remain required.

- [x] Users authenticate with Miniflux. Reader provisions or recovers each user's own reader-app key at sign-in. No bulk account migration or password storage is required. Numeric identity controls access, including after a rename. Reader suspensions persist across restarts.
- [x] Administrators can inspect the directory and manage another user's Reader access and sessions after reauthentication. User creation, passwords and Miniflux role changes remain in Miniflux. The approved live feature set includes profile language and time zone, subscription management, English and Mandarin narration, translation, queue controls and background preparation.
See the [v3H.25 activation checks](RELEASES_3H23_25.md#v3h25) for the current release. The following results cover the original v3H.18 rollout.

- [x] Pre-activation backup under the Windows user's local Reader directory in reader316/backup318. Database integrity and file comparisons passed before and after login verification. The comparison covered two account records, 158 WAV files, 158 clip records, 124 translation versions, 40 activity records and the existing schedule. Review caches were kept separate.
- [x] 225 backend tests with sockets blocked, 13 frontend unit tests, eight multi-user browser regressions, lint, type checks and the accounts build passed. Additional mocked users covered registration outside the old list, concurrent sign-in, suspension and re-enabling across restart, renaming and loss of admin rights.
- [x] Health and Firefox checks on port 8080 verified the deployed build, dev's directory and dev2's denied admin access. Both test sessions were signed out. Before and after, dev had 127 articles (108 unread, 10 starred), two feeds and three categories. Dev2 had no articles or feeds and one category. No additional real users were signed in for testing.

### Rebuild and restart

From the repo root with the existing private configuration and dependencies, stop only the active Reader after draining work and backing up data. Then run

```powershell
Set-Location frontend
npm.cmd run build -- --mode accounts --outDir ../.tools/dist325accounts
Set-Location ../backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Verify the health version, login and account isolation. Preserve the external master key and data directory together. To roll back, stop the service, preserve the latest data, restore v3H.18 and its dist318 bundle, and retain the all-account configuration. Keep subsequent users' records intact. An application rollback cannot undo changes already synchronized to Miniflux.

## Synthetic interface review

The following instructions describe the separate synthetic build. Open [the local preview](http://127.0.0.1:8094/) and look for **v3H.12**. Use only synthetic inputs. The port 8080 Reader, Miniflux, the provider services and their data are outside this review.

## Start and stop

From the repository root with the existing offline development tools installed, run

```powershell
Set-Location frontend
npm.cmd run build -- --mode management --outDir ../.tools/dist3h
Set-Location ../backend
.\.venv\Scripts\python.exe -B sample_management.py
```

Use Ctrl+C to stop a foreground preview. The preview runs on loopback and uses a dedicated cookie, separate frontend assets, and a separate marked directory under `.tools/review3h`. Restarting preserves the synthetic users and review changes. The launcher refuses non-empty unmarked storage. No production migration is included. To roll back, stop only the preview. The earlier Reader needs no changes.

Alice (administrator) and Bob (standard) use the lowercase usernames `alice` and `bob`. The synthetic password is `reader-demo`. Kim starts without Reader access. Use separate browser profiles for simultaneous sessions. Audio is silent and discovery is deterministic. Entering a website does not fetch it. Use `https://science.example.invalid` to see two choices.

## Interface review

- [ ] Expand a category. Select a feed and check its unread badge, heading and Play All scope. Reload and check the expanded category. Expansion is saved per workspace on this browser.
- [ ] Use **+** beside Categories to discover a feed or subscribe directly. Try a duplicate. Use the adjacent settings button to filter errors, edit a title, move several feeds, hide a feed, disable updates and request a refresh. Refresh all reports a request for eligible feeds, without claiming completed retrieval.
- [ ] Create a category, move a feed into it and attempt deletion without choosing a destination. Select a destination and confirm. Check the feed survived. Unsubscribing separately warns about article removal.
- [ ] Export public feeds. Preview the file again and verify duplicates are skipped. New OPML files can contain up to 500 feeds and 512 KiB. Check the proposed categories and addresses before confirming. Reopen the file after an interruption to reconcile against the current library.
- [ ] Open **Profile and security**. Check the connection, change synthetic Miniflux language and time zone, and test signing out after a password change. These profile settings do not translate the Reader controls or change playback language. Disconnect forgets the local Reader credential and ends sessions. Sign in again to recover.
- [ ] As Alice, open **Administration**. Check session counts, audio usage and recent actions. Create a synthetic user and explicitly allow Reader access. Check role changes, password reset and session revocation. These operations require the acting user's password.
- [ ] Disable Bob's Reader access in a second browser. Verify access stops on the next request, then re-enable it and sign in again. Check subscriptions and saved work remain. As Bob, check that administration is unavailable.
- [ ] Start playback and open subscription settings or Administration. Verify the current player stays mounted when returning to the Reader. Try the management tabs on a narrow screen.

## Boundaries and compatibility

- The mock implements the reviewed Miniflux 2.3.5 contract. Catalog and account requests use an in-process HTTP transport. The synthetic launcher does not mount the live registry. The separate, temporary 3H.17 launcher is described below. No production credentials are needed.
- The Reader checks session, device and origin. Authority and ownership are based on numeric account ID. Sensitive actions recheck identity and administrator authority where applicable. The directory projects identity, role, local admission, session count and audio usage. No impersonation, account deletion or username editing is provided.
- Reader admission is independent of upstream privileges. Disabling access invalidates sessions and pauses running preparation. Credentials and stored media remain in the workspace. Changing a password or role ends affected Reader sessions. Password changes do not rotate other application keys.
- Category deletion checks remaining categories, moves and verifies each feed, and checks emptiness before removal. A failed move stops deletion. No automatic retry follows an uncertain write. Miniflux lacks an atomic move-and-delete transaction. Concurrent changes by outside clients remain a risk for a future live design.
- Only selected subscription fields are editable. The preview excludes credential-bearing and unsupported addresses from OPML and redacts upstream error details. Public address validation is intentionally restrictive. No network fetching is enabled by this validator. A separate live review is required before any upstream import or discovery.
- Reopening an interrupted import skips URLs already present, including writes with lost acknowledgements. Check the resulting title if the feed was added before its rename was confirmed. Audit records store time, numeric actor and target, operation and outcome. Failed authorization before a change is rejected before entering the operation log.

## Offline verification

- [x] Backend tests with sockets blocked, including stale import confirmation, uncertain acknowledgements, interrupted moves, account renaming across restart, hidden counts, cross-account access and role changes.
- [x] Frontend type checking, lint, unit tests and production builds for the synthetic review modes.
- [x] Firefox regression and management tests. Cached sidebar expansion measured 18 ms at p95 for 20 expansions on the synthetic review library. The target was under 100 ms.
- [x] Four-hour management endurance verification. Both runs passed the synthetic upstream SQLite integrity check and verified isolation of media requests.
- [x] 222 backend tests, 13 frontend unit tests and 38 Firefox tests passed (24 Reader, 8 multi-user and 6 management). Ruff lint and formatting of changed Python files passed. Repository-wide format checking still flags three unchanged files, app/voice_review.py, tests/test_audio.py and tests/test_translation.py. The backend suite emitted one Starlette test client deprecation warning.
- [x] Owner interface review approved at 3H.13.
- [x] Owner approved permanent activation for all Miniflux users.

Run the management suite with the backend virtual environment on PATH and port 8094 free. From `frontend` run `node_modules/.bin/playwright.cmd test --config playwright.management.ts`. It launches its own temporary preview. From `backend` run `.\.venv\Scripts\python.exe -m pytest --disable-socket` and `.\.venv\Scripts\python.exe -B -u management_endurance.py 14400`. The endurance command uses a temporary directory, blocks socket connects, waits on a monotonic clock and exercises simulated media clients through ASGI. It does not exercise physical audio hardware or live services.


### Endurance results · 28 December 2026, Sydney

Each independent run used 20 accounts, 50 sessions, 200 categories, 2,000 subscriptions and 50,000 synthetic articles. Every cycle checked account identities, device counts, denied administrator and cross-account article requests, and five concurrent simulated players. The expanded workload also tested duplicate subscription attempts on every cycle and launched five bilingual batches every ten cycles.

| Workload | Elapsed seconds | Cycles | Streams | Batches submitted | Cached library p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial | 14,400.55 | 473 | 2,365 | 5 | 2.61 ms |
| Expanded | 14,400.53 | 472 | 2,360 | 240 | 2.66 ms |

The cached request target was under 150 ms. Timings measure in-process ASGI requests. The counts describe mock submissions and silent media responses. Live performance remains unmeasured.

## Temporary live review through 3H.17

- [x] 3H.14 verified both profiles, subscription reads and directory permissions. The initial dev library had 122 articles.
- [x] 3H.15 used dev2 for a temporary BBC Technology subscription, editing, refresh, OPML round trip, duplicate detection and move-before-delete. Restored one original category and zero feeds or articles.
- [x] 3H.16 verified profile restoration, permission boundaries, access and session controls with isolated Reader storage.
- [x] 3H.17 ran Firefox against the integrated Reader on loopback port 8095. Verified both password logins, the administrator's two-user directory, standard account restrictions, dev2 language and time zone changes and restoration, temporary category creation, discovery, subscription, feed filtering, removal and category cleanup. Disabling access ended the staged session. Re-enabling allowed a fresh login. Explicit revocation ended that session.
- [x] The final read-only browser pass confirmed that the review no longer requests unavailable media status. The 223 socket-blocked backend tests, 13 frontend unit tests, lint, type checks and review build passed.

Both 3H.17 comparisons matched the immediately preceding baseline. Dev had 124 articles, 105 unread, 10 starred, two feeds and three categories. Dev2 had one category and no articles or feeds. Both profiles returned to English and UTC. Production Reader account records and sessions compared equal. Normal authentication timestamps, logs and allocated IDs can change.

The historical 3H.17 review used .tools/dist3h17. Its restrictions below applied only to that build. The explicit --temporary-live-review launcher requires separate live authorization for another run. It reads the two existing keys from the Reader store in read-only mode and re-encrypts them for temporary storage. The review restricts subscription changes to newly created test resources and one public feed on dev2. Profile changes are limited to the two verified settings combinations. Only dev can change dev2's staged admission or revoke its staged sessions. Key provisioning, user creation, role and credential changes, article writes and media generation are disabled. Review access settings and sessions are disposable. The temporary server was stopped. Port 8080 was neither upgraded nor restarted. Permanent integration must address durable admission, the subscription write policy and coexistence with media and article writes before rollout.

## Phase 3H.18 · full Reader review

The previous two-account review ran on port 8095. It is now offline. The following notes describe that review.

**This review uses live Miniflux.** Subscription, category, profile and article changes persist there. Completing playback marks an article read. Use the read control to reverse it. Reader session controls apply only to the review. User creation, role and credential changes remain unavailable. Existing Miniflux keys are required.

- [x] Public HTTP(S) subscriptions and normal category names enabled for both accounts. Credential-bearing addresses, private hosts, nonstandard ports, query strings and unsupported paths are rejected. DNS checks run on the Reader host. Miniflux remains responsible for rejecting unsafe destinations and redirects when fetching.
- [x] Local translation, English and Mandarin audio, queue management, background preparation and confirmed article actions enabled. Each review account has its own isolated storage under the ignored .tools/review3h18 directory. Existing recordings and preferences on port 8080 are neither migrated nor shared. Cache misses are expected on first use.
- [x] 224 backend tests with sockets disabled, 13 frontend unit tests, eight mocked multi-user Firefox tests, lint, type checking and frontend build passed. Article actions and completion behavior were tested against mocks.
- [x] Live Firefox verification with local providers checked feed-specific queues of 27 and 20 items, a one-article bilingual batch per account, translation text, both audio streams, playback and pause. Dev reused cached audio. Dev2 could not retrieve dev's recording. Discovery and subscription worked for https://www.smh.com.au/rss/property.xml in a temporary dev2 category. Both resources were removed.
- [x] Profiles, article read and starred states, feeds and categories matched the baseline. Dev retained 127 articles, 108 unread and 10 starred. Dev2 returned to one category with no feeds or articles. The original Reader account and session records compared equal.
- [x] Owner approved the full review. The temporary live service was retired after activation.

For an approved restart, build from frontend with `npm.cmd run build -- --mode reviewlive --outDir ../.tools/dist3h18` and run `.\.venv\Scripts\python.exe -B review_management.py --temporary-live-review` from backend. Stop only that review process to take the preview offline. Its isolated storage survives restarts. Stopping the preview does not undo live changes.

## Saved history searches

Press / or click the magnifying glass beside Search and enter English keywords. Enter runs a new search across original articles available to the signed-in account, including read and unread items. The Reader uses the [Miniflux 2.3.5 entries search parameter](https://github.com/miniflux/v2/blob/2.3.5/internal/api/entry_handlers.go) with normal global visibility. Results depend on retained entries and upstream indexing. Local translations and purged articles are outside this search.

The Search branch numbers queries in display order. The account stores up to 20 distinct queries of up to 120 characters each. The last result count refreshes when the search runs. Hover over a truncated label for the full query. The superscript × removes the saved query even when there are zero matches. Undo restores the last removed query during this session. Removing a query leaves subscriptions, articles, translations and recordings intact.

Check the popup, pagination, collapse, empty results, tooltip, deletion, Undo and persistence with the synthetic browser test in frontend/search-review.cjs on port 8098. The fixture matches terms case-insensitively and does not emulate the full Miniflux search engine. See the [completed read-only verification](RELEASES_3H23_25.md#v3h25) for the live results and timestamp tie behavior.
