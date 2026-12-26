# Phase 3E · Bilingual preparation

## Scope

Stages 3E.1–3E.10 use synthetic English articles exclusively. The review instance serves the sample library on [port 8087](http://127.0.0.1:8087/). It remains isolated from the dev Reader on port 8080.

## Running the review

Keep the existing loopback English, translation and Mandarin Studios running on ports 8880, 8881 and 8882. From the Reader repository in PowerShell, with port 8087 free, run

~~~powershell
Set-Location frontend
npm.cmd run build -- --outDir ../.tools/dist3e
Set-Location ..
.\backend\.venv\Scripts\python.exe backend\sample_preparation.py
~~~

Use the existing Reader password. The launcher takes only the local login hash from the Reader configuration. It forces synthetic mode and read-only controls, checks the source class and uses a separate data/preparation-review directory. Local Studio keys remain on the backend. Run one process per data directory. Stopping the process stops the timer. The launcher does not create Windows tasks or start any services at boot.

## Workflow checklist

- [ ] Open **Prepare** beside Play All. In **Overview**, select loaded articles, all matching, the current queue, individual articles or articles from the focused item. All matching uses the Reader snapshot and its configured article limit. Check that the three readiness counts and fully prepared count match your selection.
- [ ] Compare English only, Translation only, Mandarin only and Bilingual. Mandarin includes the translation it depends on. Selecting a preparation profile leaves playback order unchanged.
- [ ] Prepare missing assets. Check the per-asset outcomes in **Batches** and inspect article details. Run again and confirm the previously generated assets are reused. Check that preparation does not start playback.
- [ ] Change a voice and prepare missing again. Only new recordings should use the new voice. Choose a limited selection and try **Batch regenerate**. Check the affected assets and count before confirming. Dismiss a second confirmation and verify that no batch starts.
- [ ] Regenerate translation only. A changed translation requires a matching Mandarin recording. The old recording is associated with the previous translation. Translation + Mandarin replaces both in sequence. A failed new recording is never presented as ready. An already published translation remains available if its dependent recording fails.
- [ ] Try pause, resume, cancel and retry failed. An already submitted provider call may finish. Failed translation blocks its corresponding Mandarin stage. English work can still succeed. An interrupted manual replacement requires explicit action.
- [ ] Check reading and listening during preparation. Focus an article to see cached assets and verify the controls stay in place. Try keyboard navigation, pause and resume, language switching and clearing the queue.
- [ ] In **Schedule**, start with one article per cycle and a five-minute interval. Select the profile, categories, age, daily cap and optional hours. Save, then use **Run now**. This uses saved filters and limits but bypasses the time window. Observe recent checks.
- [ ] Enable persistence explicitly when saving the schedule to continue after logout and backend restarts. Close the browser, return after a cycle and inspect history. Disable the sample schedule and save again when finished.

## Operation and storage

Scheduling defaults off. A new bilingual schedule proposes unread articles, all visible categories, 15 minutes, 50 articles per cycle and 500 per local day. One persisted schedule per library uses the Reader machine's local clock. Start hours are inclusive and end hours exclusive. Windows may cross midnight. Elapsed intervals and local calendar-day quotas are distinct. A restarted persistent timer waits at least 30 seconds and honors a later saved due time. Missed intervals do not cause a backlog of overlapping cycles. Unattended work needs the backend and the relevant local Studios running. A schedule without persistence uses the session that saved it.

The scheduler scans up to 5,000 entries per selected view per cycle and merges unread and starred by ID. Age is based on publication time. With an age limit, entries without that timestamp are excluded. The daily cap counts selected articles, including failed attempts. A same-profile scheduled item that was generated or failed today is skipped for the rest of that day to limit repeated work under cache pressure. Manual retry remains available.

Groups of five run English, translation and Mandarin stages in order on the shared priority dispatcher. Cache reads bypass admission. Foreground playback and queue look-ahead have priority over manual and scheduled batches. The dispatcher cannot preempt inference already underway. Transient failures allow at most two additional stage attempts. Validation errors are reported. Generation time includes any wait for the dispatcher. The dashboard estimates duration from recent stage medians. GPU name is shown when available. Dedicated GPU memory telemetry is not required for operation.

The local SQLite audio index gains plans, stages and cycles tables at startup. Existing English-only work and session schedules keep their semantics. No original article bodies, passwords or session cookies are saved in those tables. Active jobs are reconciled on startup. Interrupted scheduled missing-only work can continue on the next authorized check. Previous settings and versions are retained in the existing stores. The combined audio limit is unchanged. Queue and playback protection applies to pruning. Clear cached languages separately in Audio settings. Translation history remains separate. No automatic expiry is added to recordings.

The optional READER_DEV_PREPARATION capability defaults off. The installed dev Reader enables this capability. Dev scheduling requires the existing origin, account, audio, translation and Mandarin gates and an explicitly saved enabled schedule. Before scheduled discovery the Reader checks version and user identity, with username dev and ID 3 required. The scheduler uses the read-only Reader source. An authorization failure disables scheduling. The tests for these checks use a mock transport.

For rollback disable the schedule, set READER_DEV_PREPARATION=false, stop the Reader and return to the previous frontend and backend together. Keep the data directories. The additional tables require no destructive reverse migration. Do not run an older scheduler against active bilingual work.

## Verification and measurements

Before local inference the baseline passed 175 backend cases, 12 frontend unit tests and 23 mocked Firefox scenarios. After additional restart, identity, profile-change, disk and queue checks, the revised suite passed 180 backend, 12 frontend and 23 Firefox cases. Backend lint, frontend lint, type checking and the isolated build passed. The Python suite reports the existing Starlette TestClient deprecation warning.

For local measurements, use the same checkout and Studios. Each command uses its own temporary library, restricts network connections to loopback and bypasses Miniflux. The second command requires two wall-clock hours.

~~~powershell
.\backend\.venv\Scripts\python.exe backend\preparation_endurance.py --benchmark
.\backend\.venv\Scripts\python.exe backend\preparation_endurance.py --two-hours
~~~

Each row below used ten different synthetic items with all three assets initially missing. Runtimes are single sequential measurements on the development PC. The first run included model loading. Order, differing articles and warm caches limit comparisons.

| Group size | First run (s) | Warm repeat (s) | Revised Windows build (s) | Revised median readiness check for 10 cached items (ms) |
|---:|---:|---:|---:|---:|
| 1 | 19.25 | 9.28 | 9.23 | 2.61 |
| 5 | 7.58 | 7.48 | 7.55 | 3.22 |
| 10 | 7.12 | 7.00 | 7.11 | 2.88 |

Five remains the default to make the first group available earlier. Across 30 revised articles, median English, translation and Mandarin stage times were 123, 421 and 136 ms respectively. The corresponding p95 values were 243, 974 and 176 ms.

A separate isolated Firefox run prepared five articles and started a further 18 articles in the background. Five cached English starts and five cached Mandarin starts took 36–99 ms from click to browser playing event, with a 47 ms median and 99 ms nearest-rank p95. Pause and resume events took 0–1 ms at browser timer resolution. There were no media errors. Ten dashboard requests took 6–12 ms. These synthetic measurements do not establish live network performance or subjective listening quality.

The first endurance run exposed Windows socket cleanup warnings after idle intervals. Local Studio clients on Windows now release idle connections after each response. The final test runs the actual scheduler without browser sessions, adds synthetic articles on five-minute cycles, closes and reopens the application lifespan and SQLite stores around the one-hour mark, and validates both audio files and the active translation for every article at completion. This is an application restart within one test process, not a Windows reboot.

### Final endurance result

The revised Windows run finished in 7,200.86 seconds with 24 completed cycles, 24 active translations and 48 valid recordings (24,446,112 bytes). All 12 articles prepared before the restart were still ready at completion. The next 12 were discovered without signing in. No synthetic read or star writes, stalled batches, failed stages or stderr messages were observed. The earlier run also completed, with socket cleanup warnings that did not recur in this run.

In the second hour the median English, translation and Mandarin stage times were 150, 446 and 155 ms. Their p95 values were 332, 3,514 and 5,873 ms. These include provider wake-up after idle intervals and are distinct from cached playback latency. All verification used separate synthetic data. No dev schedule was enabled.

## Live verification and activation

Phase 3E.12 used a temporary read-only Reader, an isolated empty cache and a manually triggered scheduled check with a five-article cap. All 26 Miniflux requests were GETs. The two full snapshots matched by entry ID and both flags across 109 entries (108 unread, one read, ten starred). Firefox played English then Mandarin and Mandarin then English, switched languages, advanced the queue, and resumed at the saved 2.44 seconds after reload. No browser errors were observed.

The first five-article batch finished in 7.39 s including polling. A second batch reused all 15 assets. No retries or failures occurred.

| Stage | Mean generation (ms) | Mean cached check (ms) |
|---|---:|---:|
| English | 144 | 13 |
| Translation | 1,031 | 26 |
| Mandarin | 161 | 9 |

Phase 3E.13 enabled READER_DEV_PREPARATION=true in the ignored local configuration alongside the existing dev audio, translation and Mandarin settings. The loopback Reader served v3E.13 and passed /api/health. SHA-256 comparisons confirmed all 143 existing WAV files survived the upgrade unchanged. The previous session-only selection (unread or starred, every 15 minutes) remains saved. After restart, sign in and save the schedule to arm it. Choose bilingual explicitly for legacy English schedules. Persistence is optional and was not switched on during activation.

## Mixed-language pronunciation

The owner chose B after auditioning 30 synthetic passages in each mode. Warm sequential RTX 5070 measurements include local requests, audio processing and WAV writing. The baseline already handled AI. The hybrid used zm_yunyang and bf_emma.

| Approach | Mean (ms) | P95 (ms) |
|---|---:|---:|
| A, current Mandarin | 81 | 99 |
| B, English phonemes in Mandarin Kokoro | 84 | 101 |
| C, hybrid voices | 212 | 305 |

All 14 Mandarin Studio offline tests passed. All 30 regenerated samples matched the B durations. Boxing Day and MRI Software matched the audition phonemes exactly. Technical checks do not assess perceived naturalness.

The standalone Mandarin Studio on port 8882 already includes B. For a clean original Phase 3D Studio, use [the companion patch](mandarin-studio-3E.patch) from its root with git apply --check before applying. On installations with the interim AI-only fix, remove that substitution before merging the patch to avoid processing phonemes twice. Install the updated kokoro.txt dependencies in the Kokoro environment, including en_core_web_sm 3.8.0. The local installation reused that package from English Studio. Restart Mandarin Studio. No cloud service is required at inference time. B uses the same Mandarin speaker. To hear it on a cached article, regenerate Mandarin explicitly. For rollback restore the prior Studio code and restart it without clearing recordings.
