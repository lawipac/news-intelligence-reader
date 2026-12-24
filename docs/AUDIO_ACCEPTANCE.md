# English audio acceptance · Phase 2F

## Scope and acceptance

Phases 2F.1–2F.6 use synthetic English speech only. The browser and API checks use test sessions, temporary cache directories, a sample library and mocked upstream fixtures. Local synthesis uses standalone Kokoro on loopback with no hosted voice provider. These offline stages made no connection to Miniflux. Phase 2F.8 used a separately approved dev-only check. The real Reader processes, normal cache, preferences and .env were left alone.

| Stage | Check | Evidence |
| --- | --- | --- |
| 2F.1 | Reconcile requirements and architecture | [A01–A07](REQUIREMENTS.md#phase-2-audio), [extension review](ARCHITECTURE.md#bilingual-extension-review-only) |
| 2F.2 | Detect incompatible backend | Legacy audio-enabled session shows restart instructions, leaves the list accessible and hides unsupported audio controls |
| 2F.3 | Local diagnostics and usability | Expand Audio diagnostics under Audio settings. API version, GPU, saved voice, disk, cache, activity and timings are available without a new admin service |
| 2F.4 | Recovery and failure injection | Offline provider, invalid and missing files, failed publication, competing requests, stale work, interrupted restart and authentication loss |
| 2F.5 | Queue and concurrency | Mocked 10, 50, 100 and 500-item snapshots and persistence, shared requests, priority, stop and retry, cross-tab controls, smart follow and shortcuts |
| 2F.6 | Local playback and performance | Results below |
| 2F.7 | Owner listening review | Approved by the owner. No numeric rating supplied. |
| 2F.8 | Live dev acceptance | [Passed on dev ID 3](MINIFLUX_API.md#phase-2f8-live-read-only-acceptance). All 94 entries unchanged. |
| 2F.9 | Phase 2 closure | Approved and completed |

## Reproduction

Use the locked project environments and free the test ports before launching the standard suites. Keep your ordinary Reader and test configurations separate. Run the mocked suite first. Stop if any check fails. Commands below start from the repository root in PowerShell.

```powershell
Set-Location backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test:unit
npm.cmd run build
npm.cmd run test:e2e
```

After that gate, use an already running local Kokoro Studio on port 8880. From frontend run these separately. The two browser suites share test port 8082 and are deliberately separate so normal tests do not implicitly run for an hour.

```powershell
.\node_modules\.bin\playwright.cmd test --config kokoro.config.ts
.\node_modules\.bin\playwright.cmd test --config endurance.config.ts
Set-Location ..
.\backend\.venv\Scripts\python.exe backend\benchmark_preparation.py
```

During this review, temporary copies and an isolated frontend build avoided changing the running Reader's files. The harness substituted spare loopback ports for occupied ones in the temporary copies only. Production host rules were unchanged. All local browser tests deny off-origin browser requests. The first mocked run preceded any contact with Kokoro. After follow-up fixes, the offline gate ran again before repeating the short local tests.

## Reliability observations

- The final offline run passed 147 backend cases, 11 frontend unit cases and 19 mocked Firefox cases. Ruff, ESLint, type checking and the production build passed. The Python test client issued a dependency deprecation warning.
- A simulated crash after publishing the last recording exposed an empty paused batch. Reconciliation now marks fully published work done. Unfinished or uncertain work still needs review. A lost play response and competing batches shared one synthesis.
- A disk-space probe failure reports unavailable disk data. Cache maintenance leaves valid files in place when free space cannot be determined. A replacement that cannot meet the disk reserve fails safely. Changed or missing WAV files are detected on access.
- Saving new synthesis settings preserves current recordings. The voice-switch test verified a selected replacement from Emma to Daniel without autoplay. Immediate settings such as playback speed and volume remain browser controls.
- A repeat run measured 159 ms p95 idle startup against a 150 ms goal. The Reader now avoids redundant last-used writes for closely spaced playback and range requests while renewing protection on every request. This optimization does not change the recording key or the content of audio files.

## Local results

Five short Firefox checks passed on the revised build using the local RTX 5070. These measure browser media events or handler times, not acoustic latency. Repeated timings use p95 as the acceptance statistic. The first uncached article took 146.4 ms inside the worker and its replacement took 134.5 ms. Studio was already running, so these are not model cold-start measurements.

| Check | Median | p95 | Goal |
| --- | ---: | ---: | ---: |
| Cached play, 20 idle trials | 96 ms | 139 ms | ≤150 ms |
| Cached play, 20 trials during regeneration | 103.5 ms | 128 ms | ≤200 ms |
| Pause, idle / loaded | 2 / 2 ms | 3 / 2 ms | ≤50 ms |
| Resume, idle / loaded | 2 / 2 ms | 3 / 3 ms | ≤100 ms |
| 100-article status handler, 20 checks | 7.47 ms | 8.51 ms | ≤100 ms |
| Progress updates during 40 replacements | 957 ms | 970 ms | ≤1,500 ms |

The highest cached start was 272 ms at idle and 176 ms under load. The 150 ms idle goal held at p95 but was missed by one of the 20 clicks. These local results are not a bound on every click.

Ten articles containing 140.575 seconds of speech played at 2× in the short transition test. The nine gaps were 1,220–1,242 ms including the configured 1,200 ms pause. The player stopped at the end. A separate progress test confirmed that regenerating the 40 selected recordings did not initiate playback.

| Synthetic batch | Audio duration | Generation | Cached | Real-time factor |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 49.95 s | 0.844 s | 24 ms | 0.0169 |
| 50 | 266.65 s | 4.403 s | 58 ms | 0.0165 |
| 100 | 560.35 s | 8.372 s | 98 ms | 0.0149 |

These are numbered, short English harbour reports. All three warm batch factors (wall time divided by speech duration) were below 0.20. After changing synthesis speed, the 100-item repeat reused every recording in 29 ms. During generation, ten in-process cache reads through WAV delivery took 5.3–26.7 ms and one missing recording took 123.9 ms.

## Endurance method

The opt-in Firefox test uses 500 uniquely numbered editions of six fictional English briefs, one media element, 1× playback and the ordinary five-item lookahead. No seeking or clock acceleration is used. It records playing and ended events, verifies order, samples the highlight position 1.8 seconds after each start, checks for duplicate clip URLs and compares sample counts. Playback continues until both wall time and completed audio duration exceed an hour. A final partial track is stopped explicitly. The initial session started before the last-used write optimization and recovery fix. It completed 251 articles in order, with 3,602.7 seconds of speech over 3,930 seconds. Transition overhead reached 132 ms at p95, above the 100 ms target. Each card was observing changes to the global active ID. A computed per-card flag now isolates the former and current play controls.

A separate 50-transition comparison mounted 270 articles, prepared recordings and sought near the end of each track. These probes do not contribute to the hour. Median overhead dropped from 121.5 ms to 66.5 ms and p95 from 159 ms to 79 ms. The highest value after the change was 143 ms. The full endurance run was repeated with the revised controls. The sessions overlapped for approximately 18 minutes in separate Firefox and Reader processes sharing local Kokoro.

## Final endurance results

The revised 1× run passed. It completed 251 reports containing 3,602.725 seconds of speech in 3,924.932 seconds (65 minutes 25 seconds including pauses). All 251 completed reports were in order and visible at the sample point. The next recording had just started when Stop was pressed. All 252 starts had distinct clip URLs. No unexpected starts, skipped IDs, media errors, page errors or changes in sample counts were detected. With a 1,200 ms gap, median transition overhead was 45 ms, p95 was 73 ms and maximum was 88 ms. The target was ≤100 ms.

The last diagnostic snapshot showed 256 cached WAVs including lookahead, using 176,576,864 bytes of a 10 GB budget. Reader working set ranged from 68.4 to 75.9 MB across 65 Windows samples roughly a minute apart. The summed Firefox working set went from 645.0 MB to a peak of 902.7 MB and ended at 739.7 MB. The browser loaded additional rows throughout playback and reclaimed some memory. These sampled process figures can include shared pages and do not establish a long-term memory bound. The two full runs used separate temporary browser sessions and separate Reader caches. No changes were made to the regular Reader process.

## Listening review and closure

The owner approved English listening quality (2F.7) after the local Emma and Daniel review. No numeric score or new default voice was specified. [Live read-only verification](MINIFLUX_API.md#phase-2f8-live-read-only-acceptance) passed separately. The owner approved 2F.9 and Phase 2 is complete. This closes English audio acceptance for samples and verified dev ID 3. Production deployment and bilingual implementation remain outside this approval.

No new external dependencies, database migration, persistent service or provider configuration are needed. To roll back the code, restore the matching previous frontend and backend together. Preserve the audio and queue directories. Test-only data is disposable.
