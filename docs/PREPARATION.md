# Phase 2E · Background preparation

For the newer synthetic dashboard and optional persistent scheduling, see [Phase 3E](BILINGUAL_PREPARATION.md). The session-only behavior below describes the earlier English preparation system.

## Enabled for samples and verified dev ID 3

Live preparation uses the existing audio gate. The configured HTTPS origin, username dev, expected ID 3, verified upstream identity, active Reader session and both READER_TTS_ENABLED and READER_DEV_AUDIO must match. The Reader supports read-only and authorized interactive dev sessions. Preparation itself uses only upstream GET requests. Restart the local Reader after upgrading the backend and refresh the browser together to avoid an API version mismatch. To disable live audio, set READER_DEV_AUDIO=false and restart the Reader.

The scheduler starts off. Enable it explicitly in Prepare for the current session. Scheduled reads use the same timeout, rate limit and authentication failure handling as normal Reader requests. Each cycle verifies the account before listing articles. Switching off the schedule prevents further cycles. Cancel existing batches separately.

## Synthetic review

Start the standalone Kokoro Studio on loopback port 8880. Build the [frontend and start the sample launcher](AUDIO.md#synthetic-review-on-windows). Restart any older sample launcher first. Run only one Reader process per data directory. The sample launcher uses port 8081 and a separate sample-review directory. No Miniflux connection is needed.

## Try it

- [ ] Open **Prepare** beside Play All. Choose matching, loaded, focused onward, listening queue or a selection of loaded articles. Matching and focused use the same snapshot and ordering as Play All. The queue and snapshot limits apply.
- [ ] Choose **Prepare missing**. Close the dialog and reopen it. Check generated, cached, failed and remaining counts. Preparation should never start playback. Batch ETA uses the observed median synthesis time and excludes competing work.
- [ ] Change the synthesis voice or speed. Existing recordings should still play with their original voices. Hover over the play control for the recorded settings, date, length and size. Browser playback rate, volume and gap remain independent.
- [ ] Regenerate one recording or confirm **Batch regenerate** for the displayed article count. Check that cancelling confirmation leaves the audio alone. A successful replacement changes the next playback. A failed replacement leaves the previous recording available.
- [ ] Play a queue, pause, skip and stop during preparation. Verify the current headline stays in view. Check progress in the queue. Default lookahead is five, adjustable from one to twenty. The current synthesis can finish after Stop.
- [ ] Pause, resume, cancel and retry failed work. Change synthesis preferences during a batch and check that it pauses. Resume explicitly with the new settings. A batch can continue after closing the tab while its session remains valid.
- [ ] Restart the sample Reader during a batch. Interrupted work stays paused. Check interrupted replacements before retrying. No playback resumes automatically.
- [ ] Optionally enable scheduled preparation for unread, starred or both, across categories or limited to the selected category. Default interval is 15 minutes, with at most 50 articles per cycle and 500 per UTC day. Disable it after testing.

## Dispatch and recovery

One asynchronous dispatcher gives priority to direct play, individual regeneration, upcoming playback, manual batches and finally scheduled work. It never interrupts a synthesis already submitted. Requests for the same key share work. Cache reads bypass GPU admission. Four validation slots share a bounded checksum memo keyed by file attributes and checksum, with a five-minute maximum lifetime. Cache status and metadata accept up to 100 IDs. Metrics retain the latest 512 samples per operation in memory without article text.

Two batches can run at once with up to 500 distinct IDs each. An authenticated batch submits one article at a time. SQLite stores IDs, synthesis settings, progress, prior clip IDs and a 120-second work lease refreshed every 15 seconds. Credentials and article text stay out of this ledger. A single process owns the ledger. At startup it reconciles interrupted attempts against published clips, pauses unfinished batches and removes terminal history older than 30 days. A schedule must be armed again after restart or sign-out. It checks up to five pages of 100 per selected view. Scheduled work fills gaps only.

A known connection failure before submission permits up to two background retries with 5 and 20 second minimum delays, subject to a 30-second provider cooldown. Ambiguous synthesis results require manual attention. Logout or expiry blocks subsequent batch work. The current request may finish. No new operating system service or cloud dependency is required.

## Storage Option B

An active recording belongs to one isolated source/account, article ID, English language and mode (headline or briefing). Original settings, input digest, provider revision and narration identity remain metadata. Changes to text, voice, mix, speed or pronunciation never invalidate a usable recording. Mixed voices are expected. Missing or corrupt files can be rebuilt. Explicit clearing, pressure eviction and confirmed regeneration can remove recordings.

There is no age expiry. By default the cache has a 10 GB limit and reserves 5 GB of free disk space. At 95% usage it aims for 85%, discarding superseded versions first and then least recently used recordings. Playback and upcoming recordings have renewable two-minute protection. In-flight replacement protects the old version. If protected files prevent sufficient recovery, publication fails safely.

Back up the stopped Reader's audio directory before upgrading. New tables and indexes are added at startup. The old days setting is ignored. Legacy keys are adopted when the article is loaded. The Reader reconstructs both possible signatures using the original settings. When edits prevent either match, it assumes briefing mode. The newest matching recording wins and other legacy files remain eligible for storage cleanup. For rollback, stop the Reader and restore the previous code and matching directory backup together.

## Verification

The offline gate passed 138 backend tests, 11 frontend unit tests and 18 mocked Firefox tests, plus Ruff, ESLint, Vue type checking and a production build. A temporary copy of the browser harness used port 8086 instead of occupied port 8081. The Reader's host allowlist and the running sample process were left alone. The browser tests covered confirmation and cancellation without autoplay. Mocked tests covered failure preservation, priority promotion, pressure eviction, legacy migration, schedule quotas, session expiry and recovery.

After the offline gate, the benchmark used local CUDA Kokoro on a GeForce RTX 5070. The inputs were short numbered English harbour reports, each with the same synthetic excerpt. The benchmark used a fresh temporary Reader cache. The standalone Studio was already running. Reproduce from the project root with `./backend/.venv/Scripts/python.exe backend/benchmark_preparation.py`. The local browser suite runs from frontend with `npx.cmd --no-install playwright test --config kokoro.config.ts`.

| Distinct recordings | Audio seconds | New batch | Cached batch | New items/s | Wall time / audio time |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 49.95 | 934 ms | 24 ms | 10.71 | 0.0187 |
| 50 | 266.65 | 4.147 s | 57 ms | 12.06 | 0.0156 |
| 100 | 560.35 | 8.522 s | 102 ms | 11.73 | 0.0152 |

Grouping cached updates reduced the 100-hit batch from 1.888 s in the initial implementation to 102 ms. Repeating after changing synthesis speed reused all 100 in 28 ms. Across 165 renders, synthesis median/p95 was 67.31/81.05 ms. Twenty 100-ID status checks measured 7.06/7.57 ms median/p95 inside the handler. Ten cached requests during batch generation took 9.3–25.8 ms through in-process WAV delivery. One missing item took 108.4 ms. The exercise included pausing, resuming and cancelling a batch. Final WAV storage was 43,510,860 bytes. Sampled Python benchmark working set reached 60.5 MB, excluding the separate Studio, GPU and browser. These short measurements cannot predict long-form narration or sustained memory use.

All three local Firefox checks passed. Cached click-to-playing took 122, 105 and 107 ms at idle and 115 ms while preparing a separate batch. Pause and resume took 2–3 ms. The ten-track run played 140.575 seconds of audio at 2× with nine preparation requests. The nine gaps measured 1,229–1,246 ms including the configured 1,200 ms pause. The checks also covered skipping, restoring playback after reload, regenerating without interrupting the paused clip and unchanged sample read and star states. These are media events, not acoustic measurements.

## Phase 2E.9 results

The separate [live read-only run](MINIFLUX_API.md#phase-2e9-live-preparation) measured 30–80 ms for idle cached playback and 45 ms during preparation. It used temporary audio storage. The permanent account gate and scheduler were subsequently tested with mocked upstream responses. The schedule was never armed against live feeds.
