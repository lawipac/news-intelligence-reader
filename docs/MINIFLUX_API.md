# Miniflux integration — sanitized API evidence and contract

## Provenance and status
Owner's pasted terminal transcript from December 2026 (file name: Pasted text(20261220-141953).txt), plus conversation around the API tests. Owner reported all tests passed. The original file is **not included** because it contains sensitive configuration and a credential. No live calls were made by the handover author. The owner subsequently reported Miniflux 2.3.5. Phase 1B.2B confirmed the release on the development account.

Base URL: `https://news.lawipac.com`. Authentication header: `X-Auth-Token` (actual value omitted). Requests use TLS. Current official reference: https://miniflux.app/docs/api.html — follow its REST reference link; match the installed release tag rather than relying on development-branch behavior. Earlier versions may use older documentation.

## What was verified in the owner transcript
| Request | Result |
|---|---|
| GET /v1/me | JSON profile, authenticated owner account, dark sans serif, published_at descending, 100 entries/page, mark_read_on_view true, timezone Atlantic/Stanley; also sensitive custom JS and stylesheet (do not forward or copy). |
| GET /v1/categories | Seven categories below. |
| GET /v1/entries?status=unread&limit=10&order=published_at&direction=desc | JSON with total 1162, entries array. |
| GET /v1/categories/5/entries?status=unread&limit=10&order=published_at&direction=desc | Category-specific articles with nested feed/category metadata. Prior conversation summarized 490 unread Business entries at that snapshot; not a current count. |
| GET /v1/categories/5/entries?status=unread&limit=10 (jq projection) | Article metadata/content projection successful per owner's reported tests. |

The original transcript covered reads only. The later development tests verified explicit status and star updates, as recorded below. No response token is included.

| Category id | Title |
| ---: | --- |
| 4 | AI & Technology |
| 5 | Business |
| 2 | CyberSecurity |
| 9 | FactCheck |
| 6 | Fintech |
| 3 | Infrastructure |
| 8 | Sydney and Life |

Categories/counts are snapshot data, not constants. Dynamic list should come from upstream each session/refresh.

### Data observations
- Response includes total and entries. Each entry includes id, feed_id, title, content, url, language, published_at, created_at, changed_at, status, starred, tags, enclosures, nested feed/title/category. IDs are numeric and state is per authenticated Miniflux account.
- Financial Times entries commonly contain just a short plain-text excerpt. Other sources may include large HTML bodies, lists, tables, enclosures and entities. Do not claim the complete publisher article is available from RSS.
- Finextra has future-dated event entries: two showed publication dates in Jan/Feb 2027 while retrieved in Dec 2026. Mark/optionally filter future dates (or order by discovery if supported). Keep original timestamp semantics.
- Profile timezone Atlantic/Stanley produced offset -03:00 in sample entries; proposed separate client timezone Australia/Sydney. Do not change upstream settings automatically.
- Raw profile can include custom JS containing a key; raw nested feed may include cookie/password/proxy/integration fields. Never send raw response to browser.

## Synthetic, minimized upstream response fixture (illustrative, not a verbatim dump)
```json
{
  "total": 1,
  "entries": [
    {
      "id": 101,
      "feed_id": 8,
      "status": "unread",
      "starred": false,
      "title": "Example business headline",
      "content": "<p>Example RSS excerpt &amp; analysis.</p>",
      "url": "https://example.com/story/101",
      "language": "en",
      "published_at": "2026-12-20T09:00:01-03:00",
      "created_at": "2026-12-20T09:41:37-03:00",
      "changed_at": "2026-12-20T09:41:37-03:00",
      "reading_time": 1,
      "tags": ["Newspapers"],
      "enclosures": [],
      "feed": {
        "id": 8,
        "title": "Example news source",
        "category": {"id": 5, "title": "Business", "hide_globally": false}
      }
    }
  ]
}
```
A category response is an array of objects with id, title, user_id, hide_globally. Test missing/empty/HTML/entity-encoded content, future date, long excerpt and unknown optional fields. Use example.com links and placeholder values only. Add adversarial markup and secret-shaped synthetic fields to prove they are filtered.

## Endpoint evidence
| Method/path | Purpose | Evidence status |
|---|---|---|
| GET /v1/me | Check auth, project only safe fields | Owner tested |
| GET /v1/version | Installed version | Confirmed 2.3.5 |
| GET /v1/categories | Categories | Owner tested |
| GET /v1/entries | List, total, filters, pagination | Owner tested basic query |
| GET /v1/categories/{id}/entries | Scoped list | Owner tested |
| GET /v1/entries/{id} | Single entry detail | Verified with two reads and state comparison |
| GET /v1/feeds | Feed metadata | Verify |
| GET /v1/feeds/{id}/entries | Feed-specific list | Verify |
| GET /v1/feeds/counters | Unread/read counters | Verify contract |
| PUT /v1/entries | Set explicit status or starred state for selected entry IDs | Verified both directions in the approved development test |
| PUT /v1/entries/{id}/bookmark | Toggle starred state | Not exercised. Explicit updates succeeded |

Verified status, starred, combined filters, publication order, visibility and pagination as recorded below. Search and alternate ordering were outside the test.

## Live verification results

**Phase 1B.2B completed.** The final authorized run used live HTTPS transport on the development account. It matched Miniflux 2.3.5 and commit prefix `faecfa2f`. All 20 checks passed in 16 sequential GET requests. None failed, were skipped or remained inconclusive.

| Check group | Verified behavior | Result |
|---|---|---|
| Identity | Version and commit, authenticated account | 2/2 passed |
| Categories | Discovery and native counters | 2/2 passed |
| Global lists | Unfiltered unread, visible unread, all, read, starred, starred unread | 6/6 passed |
| Presentation | Global visibility, publication ordering, pagination | 3/3 passed |
| Category scope | Unread, starred, starred unread, count consistency | 4/4 passed |
| Detail | Article retrieval, timestamp availability, read and star state preservation | 3/3 passed |

### Controlled setup and restoration

An initial identity mismatch stopped verification before article reads. A replacement key confirmed the development account. The empty account lacked article evidence. Two approved categories and two subscriptions were added and retained. With the new feeds alone, 14 checks passed and six were inconclusive.

The owner separately authorized three temporary changes on that account. The following setup and restoration operations occurred outside the 16 verification GETs.

| Target | Original | During verification | Final read-back |
|---|---|---|---|
| First article | Unread, unstarred | Read, unstarred | Unread, unstarred |
| Second article | Unread, unstarred | Unread, starred | Unread, unstarred |
| Other category | Globally visible | Hidden globally | Globally visible |

The final identity and baseline comparison passed. Normal authentication logs and usage or modification timestamps may reflect the run. The evidence excludes personal article details, account counts and credentials. It establishes the tested API behavior on this account only. The web reader used synthetic data during Phase 1B.2B, and no further live operations are authorized by this record.

## Phase 1B.2B verification plan

The completed run targeted Miniflux 2.3.5 release, commit prefix `faecfa2f`. The test data intentionally reports this identity. A report with `transport: mock` cannot establish the installed version, account access or server behavior.

The default command from backend is `python -m app.compatibility`. It uses only HTTPX MockTransport and a reserved .invalid origin. The web app has no route to start the live verifier.

### Request sequence

The verifier uses GET only. All paths below are relative to the configured origin. Every entry collection uses `order=published_at`, `direction=desc`, `limit=5` and `offset=0` unless noted. Global queries 6–11 add `globally_visible=true`. Category queries include hidden content in the selected category. No requests to publisher links or the content-fetch endpoint are made.

| Order | Path | Additional parameters or condition |
|---|---|---|
| 1 | `/v1/version` | Match 2.3.5 and an 8–40 character prefix of the expected release commit |
| 2 | `/v1/me` | Require a positive user ID and the development account named dev |
| 3 | `/v1/categories` | Check IDs, titles and global visibility flags |
| 4 | `/v1/categories` | `counts=true`, check feed_count and total_unread |
| 5 | `/v1/entries` | `status=unread&limit=1`, include hidden entries to compare category totals |
| 6 | `/v1/entries` | `status=unread` |
| 7 | `/v1/entries` | All globally visible articles |
| 8 | `/v1/entries` | `status=read` |
| 9 | `/v1/entries` | `starred=true` |
| 10 | `/v1/entries` | `starred=true&status=unread` |
| 11 | `/v1/entries` | `offset=5` if the first All page was full |
| 12 | `/v1/categories/{id}/entries` | `status=unread` |
| 13 | `/v1/categories/{id}/entries` | `starred=true` |
| 14 | `/v1/categories/{id}/entries` | `starred=true&status=unread` |
| 15–16 | `/v1/entries/{id}` | Two reads of one unread entry, each compared with its original ID, read status and star flag |

Steps 12–14 prefer a category with an observed unread starred item, otherwise one with unread entries. They are skipped without a candidate. Steps 15–16 require an observed unread item. A state difference stops verification immediately without corrective writes. Concurrent clients can change results between requests. This comparison cannot attribute a change to a particular cause.

### Authorization and credentials

The live command requires the exact `--live-read-only` option, explicit opt-in via `READER_VERIFY_LIVE=true`, `MINIFLUX_URL=https://news.lawipac.com`, and a dedicated development API token in the private process environment under `READER_VERIFY_API_TOKEN`. Keep `READER_READ_ONLY=true` and `READER_ALLOW_LIVE_WRITES=false`. The CLI does not load .env, the sample Reader password, a Miniflux password, or the old MINIFLUX_API_TOKEN. Do not paste secrets into commands, files tracked by Git or chat. Remove the temporary opt-in and token from the process environment after use.

Use a fresh dedicated key for dev after addressing exposed credentials. A newly created account may have no subscriptions or articles. Never create sample subscriptions or modify article state to populate a compatibility report. Results apply only to the account tested.

The [2.3.5 authentication middleware](https://github.com/miniflux/v2/blob/2.3.5/internal/api/middleware.go) updates login and API-key usage metadata on authenticated requests. Normal server logs may record request paths and account information. Approval must cover these incidental effects. The [entry handlers](https://github.com/miniflux/v2/blob/2.3.5/internal/api/entry_handlers.go) and [category model](https://github.com/miniflux/v2/blob/2.3.5/internal/model/category.go) informed the synthetic contract.

### Evidence and limits

- Up to 16 planned GETs, with a hard cap of 20, one at a time. No automatic retries or redirects. Connect timeout 5 seconds, request deadline 15 seconds, overall deadline 120 seconds, response limit 8 MB. Verified TLS is required.
- The report prints only check names, fixed statuses, matched release identifiers, transport, request count and a safe stop reason if applicable. No profile, entry IDs, article text, raw responses, account counts or tokens are saved.
- Exit 0 indicates all checks passed. Exit 1 indicates a failure. Exit 2 indicates partial evidence. Empty filters, missing dates, changing counts and insufficient evidence of hidden entries can be inconclusive. Optional endpoints may be unsupported. Unattempted checks are skipped.
- Visibility needs a hidden example and a lower visible total. Category sums are compared with the unfiltered unread total. A zero count is valid. A missing count is never inferred to be zero.
- The verifier does not exercise feed counter fallbacks on the live server. The offline Reader preview separately tests native totals, then feed aggregation, then bounded scoped queries.

## Phase 1B.3 controlled verification procedure for future approved tests
1. Verify installed release contract and select one owner-approved test entry. Record original status and starred state via GET.
2. Use mock integration tests first. Typical status body to verify: `{"entry_ids":[101],"status":"read"}` for PUT /v1/entries (101 is a synthetic ID only; never target it live).
3. Use PUT /v1/entries with exactly one approved ID and either status or starred. Never use the bookmark toggle. Check both expected fields before changing state. Re-read after dispatch, including a lost acknowledgement. Do not replay a PUT. No credentials in logs.
4. If separately approved for live mutation, perform one change, re-read to confirm, restore original state and verify restoration even if another step fails. Avoid racing other clients; report any ambiguity rather than guessing.
5. Do not send write requests in handover, test fixtures or default readonly mode. Confirm with owner any uncertainty about version or test entry.

## Phase 1B.2C Reader verification

**Passed on the dev account only.** The approved Firefox run used an isolated loopback process, temporary local password and dedicated dev key. Startup made zero upstream requests. The successful run made 24 HTTPS GETs. Two preliminary attempts made zero and seven GETs respectively while resolving verification script issues. No upstream writes or external publisher requests were observed. Authentication timestamps and normal server logs may reflect the checks.

| Area | Observed result |
|---|---|
| Identity | Diagnostics showed dev, Miniflux 2.3.5, connected status, latency and native category totals. |
| Lists | The browser title and category badges matched API counts. Pagination, a category selection, All articles and Starred passed. |
| Detail | Structured text and publication and retrieval labels appeared. N and P changed articles. Escape restored headline focus. M and S made no changes. |
| Refresh | Reading position was preserved. The first two inspected entries retained their read and star states. |
| Mobile and logout | The list fit a 360-pixel viewport. Signing out removed the rows. The temporary server stopped. |

Missing-article recovery, expiry and account rejection were exercised with synthetic responses. A separate loopback startup check returned HTTP 200 for the homepage and health endpoint without contacting Miniflux. Personal-account access and writes remain outside this approval.

## Phase 1B.3 live verification

The owner authorized these runs on Miniflux 2.3.5 (build faecfa2f) using the dedicated dev account. Phase 1B.3A used only synthetic responses. The subsequent nine-GET preflight identified one visible, unread, unstarred article and checked it twice. Each write run rechecked the target and used its own baseline. All ten approved mutations across the API, browser and benchmark runs returned HTTP 204. No write was retried.

### Controlled API and Firefox checks

| Stage | Upstream GETs | PUTs | Evidence |
|---|---:|---:|---|
| 1B.3B API | 71 | 4 | Read, restore unread, star, restore unstarred. Confirmed each transition and independently verified the final state. |
| 1B.3C Firefox | 54 | 4 | Read button, M, S and detail Unstar button. Verified locking, retained row, browser title, category counts, four isolated history events, refresh and logout. |

Both runs started and finished with the same unread, unstarred state and all four baseline counts. Neither left a pending recovery journal. The following values were observed during the API run. The browser verified the global and category unread totals and global starred unread value at each step, plus all four at the boundaries.

| State | Global unread | Category unread | Global starred unread | Category starred unread |
|---|---:|---:|---:|---:|
| Baseline | 74 | 22 | 7 | 2 |
| Read | 73 | 21 | 7 | 2 |
| Unread restored | 74 | 22 | 7 | 2 |
| Starred | 74 | 22 | 8 | 3 |
| Unstarred restored | 74 | 22 | 7 | 2 |

Phase 1B.3D pinned the verified dev identity and enabled interactive mode in private local configuration. The homepage and health check returned 200. Unauthenticated article access returned 401. Activation made no article changes.

## Phase 1B.3E performance benchmark

Firefox used the interactive path in an isolated process with a two-write guard. The measured run made 24 GETs and two PUTs after a separate identity and baseline precheck. Both operations used a warm connection pool and cached identity. The following measurements are milliseconds.

| Action | Earlier local request | Optimized local request | Click to unlock | Click to counts ready | Request reduction |
|---|---:|---:|---:|---:|---:|
| Star | ~2270 | 294 | 304 | 808 | 87.0% |
| Unstar | ~2270 | 287 | 301 | 801 | 87.4% |

Mean request time was 290.5 ms, about 87.2% below the two earlier screenshot observations. This is one warm pair. Cold starts, percentile latency and sustained throughput were not measured. The earlier screenshot was not a controlled comparison. The confirmation GET took 277.4 and 271.2 ms to response headers. Its cause remains undetermined. Background count timing includes the 500 ms delay.

Global starred unread moved from 9 to 10 and back to 9. Final independent checks confirmed the initial unread and unstarred state, global and category unread totals of 74 and 22, and starred unread totals of 9 and 3. Both benchmark history events were verified in a temporary database, then cleaned up. Restoration does not erase authentication logs or modification timestamps.

### Phase 1B.3F publisher links

The read-only run made 12 GETs and zero writes. All 74 visible entries across two feeds carried BBC RSS campaign parameters. All 74 produced usable links after filtering. Firefox exercised the arrow, list O and detail O on each feed. Six intercepted tabs matched their intended destinations, with no referrer and no opener. Both sampled articles retained their state. Publisher page availability was not tested.

These records cover the approved development runs only. They grant no personal-account or deployment access.


## Phase 2C.6 live audio verification

Miniflux 2.3.5, verified dev account ID 3, entry 6921. The isolated Firefox run used local Kokoro CUDA FP32 and a temporary empty cache. A title and excerpt produced 10.175 seconds of mono PCM16 audio at 24 kHz. Playback advanced, Space paused and resumed it, and force regeneration left the paused version untouched. The next play retrieved the new clip ID. The initial baseline, each operation and the final independent read all showed unread and unstarred. The upstream audit counted 19 GET requests and zero writes. Normal authentication timestamps and server logs may change.

| Operation | Reader worker time |
|---|---:|
| First synthesis | 164.2 ms |
| Cached replay | 20.6 ms |
| Force regeneration | 123.4 ms |
| Replacement cache hit | 17.2 ms |

A second check used the permanent Reader gate and existing interactive dev configuration with an isolated cache and GET-only upstream guard. The audio API rejected the unverified session. After identity verification, generation took 135.9 ms and reuse took 11.1 ms. Authenticated WAV byte ranges returned the RIFF header. Four upstream GETs, no writes. Entry 6921 remained unread and unstarred.

These are individual worker timings excluding queue wait, browser startup and polling. They are not end-to-end latency guarantees. No article text, recordings or credentials are included. Regression checks passed for 130 backend tests, 9 frontend unit tests and 12 mocked Firefox tests, including denial after a new login until re-verification, a disabled flag and the wrong account ID.

## Phase 2D.7 live queue verification

The approved Firefox run used Miniflux 2.3.5, dev ID 3, local Kokoro CUDA FP32 and an isolated Reader with a temporary empty cache. The Reader had no write client. A request hook allowed only GET requests to the configured Miniflux host. All queue edits, settings, playback progress and regeneration were local.

- [x] Played five distinct unread entries in order (6979, 6978, 6977, 6976, 6974). Four preparation requests served the next four articles. Playback stopped at completion.
- [x] Measured 46.850 seconds of recordings at native speed. At 2× playback with a 1,200 ms setting, the four browser transition gaps were 1,235, 1,236, 1,236 and 1,233 ms.
- [x] Verified each active row stayed between the toolbar and player in a 1120 × 630 viewport. After manual scrolling, automatic following resumed. The final three rows ended 12 pixels above the player.
- [x] Replayed from cache, paused and regenerated. The paused source stayed intact. Next and Previous selected the replacement on return.
- [x] Switched categories without changing the queue. Removed the fourth item and appended the same filter. Only the missing ID was appended.
- [x] Reloaded without autoplay. The edited order survived and resumed at the saved 2.0-second position. Stop and Clear removed the playback source and saved queue respectively.
- [x] Independently fetched and compared status and starred flags by ID before and after. All 85 entries matched, with zero new or missing IDs.

| Account measure | Before | After |
|---|---:|---:|
| Total entries | 85 | 85 |
| Unread | 84 | 84 |
| Read | 1 | 1 |
| Starred | 10 | 10 |

The verification harness recorded 26 upstream GETs and zero writes. Normal authentication timestamps and server logs may change. The temporary Reader and cache were removed. No live article text, audio or credentials are included in the repository.

## Phase 2E.9 live preparation

The approved read-only check verified Miniflux 2.3.5 and dev account ID 3. A temporary Reader bound the preparation service to this verified session. Authenticated API calls exercised batch controls and Firefox measured playback. This run preceded permanent UI enablement. All speech stayed on local Kokoro.

Four initial Emma recordings took 862 ms including polling. Changing to Daniel and preparing missing audio reused all four. Confirmed regeneration replaced only two selected recordings. The others retained their original metadata. Preparation did not start playback. A second batch paused after seven items, then completed all 16 with Daniel and zero failures. Restoring the original preferences left existing recordings intact.

| Measurement | Result |
| --- | --- |
| Synthesis across 22 recordings, median / p95 | 105.35 / 209.77 ms |
| Cached click to playing, idle | 80, 37, 30 ms |
| Cached click to playing, batch running | 45 ms |
| Pause / resume | 2–3 ms |

| Account measure | Before | After |
| --- | ---: | ---: |
| Total | 92 | 92 |
| Unread | 91 | 91 |
| Read | 1 | 1 |
| Starred | 10 | 10 |

The full ID sets matched. No individual read or starred state changed. The harness counted 16 Miniflux GETs and zero upstream writes. Authentication timestamps and ordinary server logs may change. Temporary credentials for the local session and the test cache were discarded. No live content or tokens are stored here.

## Phase 2F.8 live read-only acceptance

**Passed and accepted at Phase 2F.9.** The four measured transitions added 29–41 ms beyond the configured pause. The 12-item batch completed without failures. The [synthetic benchmarks](AUDIO_ACCEPTANCE.md#local-results) use larger trial sets and are reported separately.

Both isolated Firefox runs verified Miniflux 2.3.5, username dev and account ID 3 before reading entries. The Reader write client was disabled and the upstream request guard allowed only GET requests to the configured HTTPS host. Each run compared the full entry ID set and each ID's read and starred states before and after. Both comparisons found zero changes.

| Measure | Before each run | After each run |
| --- | ---: | ---: |
| Articles | 94 | 94 |
| Unread | 93 | 93 |
| Read | 1 | 1 |
| Starred | 10 | 10 |

The first run verified API v2 diagnostics, the dev preparation dialog and a disabled schedule. All four Emma recordings were reused after switching to Daniel. Only the two selected recordings were replaced. Twelve additional recordings used Daniel. The batch paused after five and resumed to completion. Preparation did not autoplay. Three idle cached starts took 80, 30 and 23 ms, with one 39 ms start during generation. Pause and resume took 2–3 ms.

The first timing assertion counted six playing events for five distinct clips and five endings. The second run logged the seek and repeat playing event on the same first clip at 2.069 seconds after explicit resume. Counting starts by clip gave five ordered starts and five endings, no media errors and four gaps of 1,241, 1,229, 1,230 and 1,236 ms including the 1,200 ms pause. All five highlights were visible. Shift+X cleared the saved queue.

Across both runs the guard counted 56 upstream GET requests and zero writes. Normal server logs and authentication timestamps may change. The test used temporary local sessions, queue storage and Kokoro caches. No article text, live recordings or credentials were retained in this report.
