# Phase 3F · Bilingual Reader acceptance

## Phase 3 completion · v3F.15

- [x] **3F.13** Owner approved interface, workflow and listening quality.
- [x] **3F.14** The read-only dev run used 30 GET requests. Both snapshots contained the same 110 article IDs, 109 unread, one read and ten starred. Per-ID comparison found zero read or star changes.
- [x] **3F.15** Activated the Reader and companion Studio update locally for development. Live access remains limited to verified dev ID 3.

The original library had 108 English recordings, 110 current translations, 37 Mandarin recordings and 36 fully bilingual articles. The check preserved all 146 WAV files and 111 translation versions. In isolated storage, five articles took 4.295 s to prepare. Mean times were 152.728 ms for English, 429.984 ms for translation and 136.174 ms for Mandarin. Repeat preparation hit the cache 15/15 times with zero failures. Both language orders advanced automatically and playback resumed at 2.45 s.

The subsequent v3E.16 controls were tested with mocked articles. Switching languages keeps the current article and playback state, restarting its new track from zero. An empty queue loads all at index zero without autoplay. **×** stops and clears the saved queue across reloads. **Stop** retains position. Release checks covered 190 backend tests, 12 frontend unit tests, 24 Firefox cases, lint, type checks, the production build and 20 standalone Mandarin Studio tests.

## Isolated workflow

The development Reader remains on port 8080 with its existing bundle. The review uses a different frontend directory, a synthetic-only Reader, a separate session cookie and an independent database under data/acceptance-review. The launcher needs the existing local login hash and the two local Studio reader keys. No live account token is needed. Never change the operational configuration for this review.

Run from the repository root on Windows. Run the backend suite with the working directory set to backend. The browser tests use fixture servers. If default ports are occupied, use a separate test checkout with the fixture ports remapped consistently in the test server, test configuration, test cases and test copy of the host allowlist. Never point the tests at the running Reader.

~~~powershell
Set-Location backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp="../.tools/test3f-$([guid]::NewGuid())"
Set-Location ..\frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test:unit
npm.cmd run build -- --outDir ../.tools/dist3f
# In the disposable browser-test checkout, build its frontend/dist as well.
npm.cmd run build
npm.cmd run test:e2e
~~~

Only after passing mocks, run these commands from the original root with the three local Studios available. Port 8088 must be free for each of the last two commands. The overnight test uses headless Firefox, requires Node and Playwright and does not use the owner's browser profile. Keep the PC awake.

~~~powershell
.\backend\.venv\Scripts\python.exe backend\sample_acceptance.py --corpus
.\backend\.venv\Scripts\python.exe backend\preparation_endurance.py --benchmark
.\backend\.venv\Scripts\python.exe backend\bilingual_endurance.py --four-hours
.\backend\.venv\Scripts\python.exe backend\sample_acceptance.py
~~~

The corpus command validates existing files and skips them. It writes only the fixed synthetic examples to .tools/voice3f. To audition a different design, use a fresh review folder instead of overwriting old files. Stop the review process to roll back. No Studio or operational Reader changes are needed.

## Repeatable manual checklist

- [ ] Sign in at [the local review](http://127.0.0.1:8088/) and confirm **v3F.15** and the sample library.
- [ ] Choose **Prepare → System status**. Check each Studio, disk and cache counts, recent results and timings. Try Refresh status and Export diagnostics. Health probes are explicit, bounded metadata GETs. A busy provider can still have valid cached tracks. No background poll wakes an AI model. Unverified means the provider has not advertised a capability.
- [ ] Expand **Pronunciation review**. Compare **Play original** with **Preview exceptions**. Try a phrase and its shorter prefix, disable a rule and check that the longer enabled phrase takes precedence. Save preview rules in this browser. Rate clips and export the review. These draft edits do not alter Studio dictionaries, cached files or other evaluations.
- [ ] In Overview select the bilingual profile and inspect unavailable articles. Prepare missing for a small selection, inspect Batches, then repeat. Review prior failures and retry pending assets. The report is scoped to the current selection, capped at 500. A failed replacement with a valid prior version is still ready. Batch details retain the failure.
- [ ] Use EN, 双语 and 中文 and switch listening order in both directions. Choose Mandarin first, pause, resume, reload and follow the active article. Confirm natural article-level narration. No interleaved sentence replay. Test Space, B, Alt+J/K, Shift+J/K and Shift+X.
- [ ] Try the mobile layout. Verify that reading, retry and original links remain accessible when applicable. Sample articles deliberately omit publisher URLs.
- [ ] Review a persistent **sample** schedule only if desired, then switch it off. The test runs in disposable storage. No schedule is enabled in the owner's review library by the test.

## Implementation and recovery

B01–B04 retain Simplified Chinese title and preview translation, source-aware translation history, independent voices and a single queue row per article. An explicit language change now selects the new order immediately at the current article. The Mandarin recording belongs to a specific translation version. Preference changes alone do not trigger regeneration. Manual replacement publishes only after validation. Disk limits and explicit clearing still apply.

Health checks have separate timeout and failure results. Their output includes only allowlisted states, devices and shortened revision identifiers, without response bodies. The export uses counts and measurements, not text, IDs, cookies, credentials, URLs or provider error messages. A translation with residual formatting or no Chinese characters is rejected before the prior active version changes. The Translation Studio remains responsible for numeric and currency equivalence. Transient failures follow the existing bounded scheduler retry policy. Pressing retry in the overview requests missing assets only.

The [Mandarin Studio companion patch](mandarin-studio-3F.patch) targets the standalone 3E installation. It adds an authenticated preview, case-sensitive longest-match overrides, # to disable a line, and an explicit English phoneme capability. Installed locally after testing a disposable copy. For a fresh installation, check the patch against the installed revision, back up the code and preferences, run the Studio tests with temporary storage, then restart only that service. Restore its prior code if needed. English Studio already has separate phoneme and accent controls.

## Dedicated AI machine · design only

Keep Reader authentication, SQLite translation history, queue state and both audio caches on the Reader host. Only the selected text and synthesis preferences cross the provider boundary. Keep the existing disabled-by-default dev gates. There is no remote endpoint switch in this review.

| Service | Current local adapter | Future host responsibility |
| --- | --- | --- |
| English | 127.0.0.1 port 8880 | Kokoro, model files, voices and pronunciation preferences |
| Translation | 127.0.0.1 port 8881 | llama.cpp, model manifests, Qwen3-8B, fallback and terminology |
| Mandarin | 127.0.0.1 port 8882 | Kokoro, local English language package, Chinese normalization and exceptions |

For a separately authorized migration, inventory model revisions, verify available VRAM and preserve a local fallback. Stop each service before a consistent backup or use SQLite online backup. Include standalone dictionaries and ratings. Verify checksums on the destination. Recreate virtual environments from dependency manifests rather than copying Windows environments to Linux. Use pathlib, local service users and host-specific paths. Store new per-service credentials outside version control. Never expose the unauthenticated English endpoint directly. Require authenticated encrypted transport for all three, an allowlisted destination and bounded connections. No browser-supplied provider URLs. Use authenticated management access to each Studio separately.

Run synthetic health, pronunciation and timing comparisons first. Preserve existing cache keys through the move. Test link loss and disk exhaustion with disposable data. Limit delivery retries to operations known to be safe. On failure point the approved adapters back to the prior local services, verify compatibility again and retain all data until reconciliation. No DNS, firewall, proxy, remote host or production changes belong to this phase.

## Measurements and gates

The fixed 30-article local benchmark used groups of one, five and ten with ten distinct articles per group. The cumulative P95 measurements include queue waiting and the first group. A single sequential run is not a guarantee of sustained throughput.

| Check | Result |
| --- | --- |
| 10-item first preparations, groups 1 / 5 / 10 | 12.88 / 7.91 / 7.33 seconds |
| Median ten-item readiness checks | 3.73 / 3.34 / 3.25 ms |
| English / translation / Mandarin P95 across all 30 | 254 / 1,036 / 181 ms |
| 100 mixed-language recordings | 100 validated, first 6.47 seconds, median 80 ms, P95 106 ms |

The audition uses British English phonemes and zm_yunyang. Roman titles in this fixed corpus are expanded before submission. Clip validity and successful playback do not establish naturalness. Ratings remain the owner's decision.


### Four-hour run · 27 December 2026, Sydney

The synthetic run started around 02:20 and finished around 06:20. The server clock measured 14,401.97 seconds. A fresh Firefox profile played locally synthesized audio with output muted, English followed by Mandarin on each article. The separate mocked suite checked reverse listening order. No test opened the operational Reader or used Miniflux. All 48 scheduled cycles completed, with 52 active translations and 104 ready WAVs (54,144,976 bytes). No failed stages remained. No synthetic article state was mutated.

| Evidence | First half | Second half |
| --- | ---: | ---: |
| Newly prepared articles | 28 | 24 |
| Completed browser tracks | 612 | 607 |
| Playback errors / stalls | 0 / 0 | 0 / 0 |
| Cache service time P95, last 512 hits (ms) | 4.55 | 3.91 |
| Scheduled English stage P95 (ms) | 264 | 354 |
| Scheduled translation stage P95 (ms) | 4,064 | 3,635 |
| Scheduled Mandarin stage P95 (ms) | 6,492 | 5,577 |

Five queue moves were exercised during hour two. The test restarted the isolated Reader application and Firefox at midpoint inside the Python harness, without restarting Windows or the operational Studios. All 56 first-half WAV checksums matched at completion. After restart, the harness injected one pre-submission Mandarin connection error. The automatic retry returned valid audio in 7.14 seconds. No real service was disabled. Twelve cached click-to-playing samples including Play All yielded nearest-rank P95 of 90 ms. This small timing sample is distinct from the 1,219 completed tracks.

The scheduled stages include idle model wake-up after five-minute gaps. In particular, the nominal one-second warm Mandarin target does not describe cold requests. The 100-sample audition also had a 6.47 s first request. Keeping the cache prepared matters for immediate playback.

Over 240 one-minute samples, Reader private memory went from 50.89 to 60.46 MiB while article, job and timing histories grew. Working set ranged from 47.50 to 75.54 MiB. Process CPU time was about 71 s. Device-wide GPU memory ranged from 4,270 to 11,414 MiB across 238 samples and fell between jobs. These observations do not establish a fixed-load memory ceiling. The test did not profile browser or provider heaps.

Offline checks passed before synthesis (188 backend, 12 frontend unit, 23 mocked browser and 64 standalone numeric and recovery checks). Two additional isolated cookie and failed-asset checks brought the repeated backend suite to 190. Lint, type checking, build and the repeated 23 Firefox cases passed. The staged Studio patch passed 15 tests in a separate directory. The Python suites reported a Starlette TestClient deprecation warning. The final review smoke check used a disposable session at 390 px, verified first and last clip playback, preview synthesis, draft saving and three local service responses. No modal overflow was measured. At review time the Studio did not advertise Option B. The installed companion update now reports this capability.

### Mandarin double-dash pause

The [Kokoro worker patch](mandarin-dash-pause.patch) is independent of the dictionary preview update. It is installed locally. At normal playback speed an internal pair of em dashes (——) separates Mandarin phrases with at least 350 ms between the last and first audible samples at the worker threshold. Existing silence counts toward the gap. A run of dashes produces one break. Single em dashes, hyphens and numeric ranges retain their prior processing. More than 24 phrases fall back to comma punctuation to bound inference work. No display text or translation is edited. Existing recordings require explicit Mandarin regeneration. Allow the worker to unload when idle before testing new code.
