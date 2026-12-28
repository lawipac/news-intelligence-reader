# Listening queue · Phase 2D completed

## Sample review

Use the [sample launcher](AUDIO.md#synthetic-review-on-windows). The ordinary Reader configuration may have live access enabled. For this review use only the isolated synthetic launcher and loopback Studio. After building the frontend, run the following from the Reader root.

```powershell
.\backend\.venv\Scripts\python.exe .\backend\sample_audio.py
```

Open [sample Reader](http://127.0.0.1:8081/). The sample launcher uses the existing owner password and separate sample data. Stop it with Ctrl+C before running the mocked browser suite.

## Controls

- Play All starts with an ordered batch from the current filter. The queue limit in Audio settings (up to 500) applies per batch. Stay in the same view for automatic continuation. When the batch ends, Play All takes the next available rows, loading more as needed and skipping IDs already queued in this run. Reversal applies within each batch. The player counter, replay and saved session cover the current batch. After reloading the browser, start Play All again for continuous paging.
- After 30 complete listens or a batch change, the Reader removes fully played rows from the pane. Skipped and incomplete articles remain available. Refresh to reload the current filter. This screen cleanup does not delete articles or audio. Switching views after completion clears the finished queue. The adjacent menu options for loaded articles and starting from the focused article remain finite.
- Use the article queue menu to append or play next. Jumping by ID preserves order even when the display changes. Choosing Play All again offers replace, append without duplicates or cancel.
- In **Audio settings → Playback**, adjust **Audio bar opacity** from 0% to 100% (default 25%). The glass tint changes while you drag. Save preferences to keep it for your account. Closing without saving restores the previous tint. Controls and labels stay opaque.
- The bottom player controls pause, resume, stop, previous, next, seeking, volume and global playback speed. Stop retains progress. Clear queue discards it. Completion stops automatically and offers replay or retry of failed items.
- The drawer exposes per-item state, jump, remove, clear completed and clear queue. Smart follow lets you scroll away during the current recording. It resumes on the next article, or immediately when you use Locate. Off disables automatic following. The player reserves room for its actual height and keeps the headline visible if the article is taller than the remaining space. A different category stays open. Locate can load more pages or show the item in the drawer if absent.
- The default additional pause is 1,200 ms, adjustable between 0 and 10,000 ms. While playing, the Reader prepares up to five upcoming articles by default. Change this to 1–20 in Audio settings. See [background preparation](PREPARATION.md). Explicit synthesis already in progress takes precedence. In-flight work may populate the cache after Stop but must never start playback.
- Listening never marks an item read or changes its star. Force regeneration preserves current playback. Network and provider failures pause the queue. Individual unavailable items are reported and skipped, with a pause after three consecutive failures. If a recording cannot be decoded, retry or explicitly regenerate it. A missing or checksum-invalid file can be rebuilt on demand.

| Shortcut | Action |
|---|---|
| Shift+Space | Play All |
| Space | Pause or resume on a headline or page |
| Shift+J / Shift+K | Next / previous queued article |
| Right / Left | Seek forward / back five seconds |
| Q / Shift+Q | Toggle drawer / append focused item |
| Shift+X | Stop playback and clear the queue and saved position |
| L | Locate |
| Esc | Close a dialog or drawer before stopping |
| P / Shift+P | Play focused headline / regenerate |

## Storage and recovery

The authenticated listening routes share the audio namespace. SQLite stores one latest queue per namespace with IDs, per-item states, current ID, seconds and listening time. No article text is saved in the queue. Restore is offered for seven days and needs an explicit gesture. Titles not on the page may appear as article IDs until revalidated. Periodic checkpoints while playing are approximately five seconds apart, with immediate updates on pause and transitions. An abrupt close may lose recent progress. Browser preferences store follow mode, volume and speed. BroadcastChannel coordinates tabs of the same origin when available. Multiple devices do not share playback ownership and the last saved queue wins.

The listening table is created automatically. Clear the queue before rollback if desired. Earlier audio code ignores the additional table. A fresh sample data directory is sufficient to reset the sample review. No upstream migration is involved.

## Manual review for future runs

- [ ] Play a filter with more items than the loaded page. Try reversing order and starting from a headline.
- [ ] Browse another category, then return and locate the playing article.
- [ ] Check pace, pauses, volume, position and the playing indicator.
- [ ] Pause, regenerate and resume, then try Next and Previous.
- [ ] Refresh and confirm nothing plays until Resume listening.
- [ ] Finish the queue, inspect the summary and try Replay or Clear.

Run pytest in backend, then npm.cmd run lint, typecheck, test:unit, build and test:e2e in frontend. The mocked suite needs port 5173 in addition to the existing test ports. Only after mocks pass, run `npx.cmd --no-install playwright test --config kokoro.config.ts` with local Studio. Both test servers use synthetic fixtures. Live Miniflux verification is a separate approval gate.


## Local verification results

The mocked checks passed before local Kokoro verification. The initial suite passed 133 backend tests, 11 frontend unit tests and 17 mocked Firefox tests. The subsequent viewport regression run passed all six listening tests, including five consecutive highlighted rows at both 1280 and 360 pixels wide. Lint, type checking and the frontend build passed. The real loopback Kokoro checks used synthetic English only, including single playback, continuous listening and control timing. These local tests made no Miniflux requests.

Firefox collected 40 unread sample articles from a 30-row initial page in the mock test. The recovery test removed and re-appended an item and located queue item 37 by ID. Tests covered category changes, a late response after Stop, retry after three consecutive failures, two-tab coordination and authentication expiry.

With local Kokoro, ten recordings totaling 140.575 seconds played at 2x, with nine preparation requests and nine measured gaps of 1210-1245 ms for the 1200 ms setting. Playback stopped at the end. The synthetic read and star values stayed unchanged. Regeneration preserved the paused recording and reload required an explicit resume. Measurements use browser media events, not acoustic output.

A first cached start took 225 ms. After returning fast cache hits in the initial job response, three Firefox click-to-playing measurements were 119, 104 and 119 ms. Pause measured 2 ms in all three trials and resume measured 2, 3 and 2 ms. These short local trials do not guarantee background playback, device-specific latency or long-session reliability. The ten-article run preceded that cache optimization. Single-article and control timing tests were rerun after it.

## Performance benchmarks

| Measurement | Synthetic Firefox run | Live dev Firefox run |
|---|---:|---:|
| Completed articles | 10 | 5 |
| Recording duration at 1× | 140.575 s | 46.850 s |
| Playback speed | 2× | 2× |
| Preparation requests | 9 | 4 |
| Configured pause | 1,200 ms | 1,200 ms |
| Observed gaps | 1,210–1,245 ms | 1,233–1,236 ms |
| Additional transition time | 10–45 ms | 33–36 ms |

Gaps measure the interval between browser ended and playing events. Recording durations exclude the gaps. The control timings above came from the synthetic run only. [Live queue checks and account comparison](MINIFLUX_API.md#phase-2d7-live-queue-verification) passed under separate approval.

## v3H.22 playback review

[Open the synthetic Reader on 8096](http://127.0.0.1:8096/). This is an offline review of the playback workflow. Each language uses a silent 10-second WAV. Repeated headlines belong to different synthetic stories, so compare the sample ID with the number prefixed by # in the player.

1. Sign in as `bob` with the synthetic password `reader-demo`. Choose Unread, then English → 中文.
2. If the mode change populated a stopped queue, press ▶ in the player. Otherwise click Play All. If prompted, choose Replace queue. With the default settings the queue contains 500 articles.
3. Check that English and Mandarin highlight the same ID. The completed article should remain in the list as read until refresh. The next article should follow the visible ordering.
4. Scroll away. Press **L** to locate immediately, or leave the pane alone until the next article starts. Smart follow allows manual reading during the current article. Always and Off remain available.
5. Open the queue with **Q**, select an article near position 30, then watch the transition to 31. Check that the player and toolbar do not cover the highlighted article. Close the player with **×** to clear the queue.
6. A recovered item missing from the filtered page can appear separately above the results. It does not affect pagination. Inaccessible entries show a warning. The test does not establish behavior on the live instance.

### Recreate the review

With the repository dependencies installed, run from the repository root when port 8096 is free.

```powershell
Set-Location frontend
npm.cmd run build -- --mode playback --outDir ../.tools/dist322
Set-Location ../backend
.\.venv\Scripts\python.exe sample_playback.py
```

This launcher skips dotenv, uses an in-process Miniflux fixture, and keeps review files under `.tools/review322`. Stop the launcher with Ctrl+C. Use `sample_playback.py --test` for a fresh disposable test library. Port 8080 and the deployed bundle are separate.

Run from another terminal at the repository root using the disposable server and installed Edge.

```powershell
node frontend/playback-smoke.cjs
node frontend/playback-reflow.cjs
node frontend/playback-review.cjs
node frontend/playback-review.cjs --all
```

The smoke test uses the default simulated backend and normal clip timing. The layout test reorders the snapshot, shifts earlier content and removes a row from the page. The long run uses 100 ms PCM clips in Edge, zero gaps, stubbed media jobs, session and lease endpoints, and the mock backend for snapshot, pagination and confirmed read updates. It checks the order, language, active row and viewport through 1,000 clips. It does not benchmark inference, persistence or multi-device contention.

### Offline review results

The final build passed 500 unique articles, 1,000 ordered English and Mandarin clip starts and 500 confirmed synthetic reads. No active-row or viewport mismatch was reported. An earlier development build paused at article 326 for an undetermined reason. The final run passed that point and completed without manual intervention. The default-timing smoke check and the layout recovery test passed. Backend tests passed 225/225 and frontend unit tests passed 14/14. The owner approved the workflow review.

### v3H.22 live verification and activation

- [x] Verified dev ID 3 only on isolated loopback port 8095. The live queue had 110 distinct unread IDs. The first 30 matched the displayed order. The test played two consecutive articles spanning the page boundary, not the entire live queue.
- [x] English and Mandarin stayed on each article for both clips. Durations were 13.875 and 13.154 seconds at position 30, then 13.875 and 13.459 seconds at position 31. All four starts had the correct row visible. **L** restored the current row after scrolling. Smart Follow returned automatically at 31 with 60 rows loaded and the previous row retained.
- [x] Both automatic read updates returned HTTP 200. Independent reads confirmed both changes, followed by restoration to unread. All 129 original article states matched afterward, with 110 unread and 10 starred. The temporary live server was stopped.
- [x] Built the accounts bundle separately from the synthetic review. Backed up the previous build, configuration, external master key and Reader data before restarting only port 8080. Existing account admission and suspension rules remain in force. The production health response reported v3H.22 with synthetic mode off. A clean Edge session displayed the v3H.22 Miniflux login screen.
- [x] Database integrity checks and comparisons preserved three account records, one valid session, 298 WAVs and clip records, 192 translation versions, 137 activity records, two saved queues, two schedules and preferences. No additional live playback writes were made during activation.

For subsequent restarts follow the [accounts build and restart instructions](MANAGEMENT_REVIEW.md#rebuild-and-restart). No schema migration was needed. To roll back, stop only the Reader, retain current data, and use the previous release (fb72325) with its matching accounts bundle in `.tools/dist318`. The pre-upgrade backup is stored privately outside Git. Restore data only if necessary to avoid losing later user activity.
