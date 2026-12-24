# Listening queue · Phase 2D completed

## Sample review

Use the [sample launcher](AUDIO.md#synthetic-review-on-windows). The ordinary Reader configuration may have live access enabled. For this review use only the isolated synthetic launcher and loopback Studio. After building the frontend, run the following from the Reader root.

```powershell
.\backend\.venv\Scripts\python.exe .\backend\sample_audio.py
```

Open [sample Reader](http://127.0.0.1:8081/). The sample launcher uses the existing owner password and separate sample data. Stop it with Ctrl+C before running the mocked browser suite.

## Controls

- Play All takes an ordered snapshot of the current filter. The adjacent menu supports loaded articles or starting from the focused article. Maximum 500 unique IDs, configurable from Audio settings. If a collection is partial, the player shows the number collected. Reversal applies to the collected selection.
- Use the article queue menu to append or play next. Jumping by ID preserves order even when the display changes. Choosing Play All again offers replace, append without duplicates or cancel.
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
