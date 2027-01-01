# Phase 3B · Bilingual Reader acceptance

## Scope and service boundary

Stages 3B.1–3B.8 cover local English to Simplified Chinese headline and excerpt translation. No Miniflux request, production configuration change or Mandarin speech generation is required. The full feed remains available in the detail dialog as original text. English audio settings, existing recordings and queue order remain independent of reading language.

The browser uses the authenticated Reader API only. Session, host, origin and X-Reader checks apply. The Reader selects text from the projected article it received, never a browser-supplied prompt. It sends only title, excerpt, local model and target to the sibling news-translation-service. The Studio exposes bearer-protected /v1/health, /v1/capabilities, /v1/revision and /v1/translate on loopback port 8881. Its private inference server uses 8883. Article requests bypass laboratory vote and translation storage. Keep the bearer key in the Studio data directory and out of the browser, source control, URLs and logs. See the sibling Studio README for provisioning.

The Reader feature defaults off. The sample launcher explicitly disables live reads, writes and live translation and reads only the owner login hash from the local environment file. A separate, default-off READER_DEV_TRANSLATION gate also requires the approved dev origin, username, expected ID 3, verified identity and active session. Both flags are enabled in the local ignored configuration for the approved dev deployment.

## Start the review on Windows

Use the existing standalone Studio with its private Reader API, local key and model manifest, and the standalone English Kokoro service on port 8880. From the Reader root run the following in PowerShell.

~~~powershell
Set-Location frontend
npm.cmd run build -- --outDir ../.tools/dist3b
Set-Location ../backend
.\.venv\Scripts\python.exe sample_translation.py
~~~

Open [the synthetic Reader](http://127.0.0.1:8083/) and sign in with the existing Reader owner password. The separate build avoids replacing the assets of an already running Reader. The preview uses data/translation-review. Stop the foreground server with Ctrl+C. To roll back, stop this preview and leave translation disabled. No existing Reader database migration is needed.

## Interface review

- Switch between **EN**, **双语** and **中文**. The language and automatic preparation policy persist per browser and library. In bilingual mode each Chinese headline and excerpt follows its English counterpart.
- Focus an article. **T** toggles a translation or requests it. **Shift+T** opens history and the regeneration controls. **B** cycles display language. **Alt+T** opens preparation. The corresponding controls work when shortcuts are disabled.
- Open a headline to inspect translation time, model and version, original feed information and history. Regenerate with the alternative model, restore the prior version, and confirm the audio queue and article flags remain unchanged.
- Choose manual, visible plus five or loaded preparation. EN stops new automatic work. A batch can target loaded articles, all matching, the current category, the playback queue or selected unread items. The safety cap is 500 per selection. Narrow larger filters first.
- Prepare missing skips existing results. Batch regeneration requires confirmation of count and provider. Pause or cancel pending work. The in-flight translation can finish. The queue belongs to the open tab. Refresh keeps completed versions and discards pending requests. Prepare missing resumes outstanding work.
- A failed translation offers retry. Previous working content remains active. An invalid or unavailable result never silently substitutes English for Chinese. Explicit deletion and clearing require confirmation and permanently remove the selected history.

## Storage and scheduling

SQLite is separate per sample or verified development library. The active pointer is scoped by article and source hash including language direction. Each version records provider-specific model revision, glossary digest, policy, target, timing and timestamp. Source changes hide outdated text from the current article and retain it in history. A model or glossary update does not replace saved text. New results activate inside one transaction after source and session rechecks. No automatic expiry. A future Mandarin recording must use the exact active translation version.

The browser orders work by explicit request, focus, playback, visibility, look-ahead and batch. The backend deduplicates in-flight requests, bounds pending work and uses the same non-preemptive dispatcher as English synthesis. Playback and immediate audio preparation take priority. Cached audio bypasses model admission. From Phase 3D.12, the Reader allows 60 seconds including dispatcher wait, with a 30-second timeout per Studio request. Studio retries validation once per model, splitting the headline and excerpt into separate requests if Chinese is missing. It validates against the original text and saved glossary. Recognized names such as COVID-19 can use Chinese equivalents while nearby amounts still require numerical agreement.

After a recognized validation rejection, the Reader rechecks authorization and source freshness before trying local HY-MT1.5-7B once. Explicit Tencent requests never switch back. Transport, authentication and unknown errors do not trigger fallback. The accepted model appears in version history. Existing translations remain active until a valid replacement is saved. To activate, update the separate Studio (including recovery.py), rebuild the frontend, restart Studio and Reader, then refresh the browser. No database migration is required. Users can retry after recovery. The checks reduce formatting and numeric errors but do not establish semantic correctness.

## Verification procedure

Run pytest and Ruff from backend, then lint, typecheck, unit tests, build and the mocked Playwright suite from frontend. Run the sibling Studio pytest suite and mocked UI test before local inference. Playwright fixtures use their own sample servers. Do not run the default suite against an occupied preview port.

For endurance testing start sample_translation.py with --endurance from backend and the same isolated UI build. This starts an isolated synthetic server on 8082 using temporary data and a test login. Stop it after the test. In frontend run node translation-endurance.cjs --check followed by node translation-endurance.cjs. The check switches models. The timed run exercises Play All, automatic and batch translation, cancellation, audio preparation, periodic regeneration, filters, display modes, two reloads and state comparison. The duration is wall time, including queue transitions and reloads.


## Local verification evidence

The mock gate passed before connecting to local inference. Final regression totals were 158 Reader backend tests, 18 Studio tests, 11 frontend unit tests and 20 mocked Firefox tests. The Studio UI smoke check, Reader lint, formatting checks for Python, frontend typecheck and production build passed. The Python test client emits a Starlette deprecation warning.

On this machine the initial Reader requests for Qwen, Tencent and Qwen took 3.77, 4.31 and 4.28 seconds including loading and inference. Warm generation across 49 active synthetic versions at a checkpoint had a 533 ms median and 1,188 ms p95 using Studio-reported generation time. The median local HTTP lookup for all 49 cached results was 2.99 ms over 50 requests. Six cached English playbacks started in 17–63 ms from Reader request to Firefox play acknowledgement during outstanding translation requests. The minimum free GPU memory observed over 67 samples during part of the run was 1,368 MiB. This is a sampled minimum, not a guaranteed reserve. GPU failure recovery was tested with a mock.

Two weekly-briefing requests initially failed validation. A stricter retry instruction for column names and edition numbering was verified separately on those samples without relaxing validation. All 49 synthetic articles subsequently had accepted translations. No human quality rating is inferred. Stopping the Studio during the controlled recovery check returned an unavailable response for regeneration while the cached version remained unchanged. Generation worked after restart. A separate check confirmed all 224 Studio versions, 100 votes and two preferences matched the pre-hardening snapshot.

The endurance browser used the initial build. The stacked bilingual headline and refresh refinements were checked separately on the revised build, including a 375 px mobile viewport and the full mocked browser suite. The Studio was restarted during endurance for outage recovery and the retry refinement.

**30-minute result.** The run finished after 1,804 seconds. Firefox reported 119 ended events, two fully completed queues, two reloads with resume, eight category round trips, 15 confirmed audio regenerations, zero media errors and zero uncaught page errors. The final ID/read/star comparison matched the initial sample library for all 49 items. The two initial validation rejections are described above. This is a wall-clock endurance test. The script samples per-clip position and misses resets at track boundaries, so the sampled positive deltas cannot measure total audible time. The temporary test server was stopped after verification. The final sample build served the sign-in page and health check on 8083.

## Live verification and enablement

**3B.9** used a temporary read-only Reader with an upstream guard restricting Miniflux requests to HTTPS GETs on the configured host. Two runs verified dev ID 3 on Miniflux 2.3.5 and compared every ID, read status and star before and after. Both runs saw 100 entries, 99 unread, one read and ten starred. There were zero membership, read or star changes across 33 GET requests. Normal authentication timestamps and server logs may change.

Firefox verified all three display modes, reload and cache reuse, selected-unread preparation, individual regeneration, restoration, two-article batch regeneration and advancing English playback during translation. Qwen accepted four of five selected pairs in both runs. The fifth lacked Chinese in a required field and was rejected without caching. Explicit Tencent regeneration succeeded. This small sample does not estimate general translation accuracy. Accepted initial generation times ranged from 362 to 509 ms. A cached lookup took 3 ms and a Qwen regeneration took 398 ms. The temporary library was discarded.

**3B.10** keeps the existing interactive dev configuration and enables translation only on the approved live account. The ignored root .env sets READER_TRANSLATION_ENABLED and READER_DEV_TRANSLATION to true and READER_TRANSLATION_KEY_FILE to the absolute path of the sibling Studio key. The Studio API and key must already exist. Neither the Studio installation nor any secret is distributed in this Reader repository. Translation does not grant write permission.

For the configured machine, start the standalone Studio and Kokoro services, build with npm.cmd run build from frontend, and run the following from backend if port 8080 is free.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
~~~

A fresh configuration check verified dev ID 3 by GET, enabled the translation and audio gates, and confirmed Studio accepted the configured key. After restart, port 8080 served the rebuilt UI and a healthy API. Unauthenticated translation access returned 401. Sign in again after restart. The authenticated browser workflow was tested in the isolated 3B.9 runs.

To disable live translation set READER_DEV_TRANSLATION=false and restart the Reader. Existing translations remain on disk. Do not delete the SQLite database to disable access. Mandarin audio and production enablement remain outside Phase 3B.

## Phase 3D.11 through 3D.13 completion

### Phase 3D.11 numerical validation

Studio normalizes abbreviated monetary amounts in currency context, written years and percentages. The validator rejected the equivalent Chinese amount for a $700m settlement before the change. Local Qwen passed on its first attempt in 0.47 seconds after the change. Incorrect amounts remained rejected. The Reader displays allowlisted validation reasons and retains the previous working version on failure. The 164 backend and 39 Studio tests passed before inference. Studio policy 3D.11 and the local translation endpoint were verified after restart.

### Phase 3D.12 local verification

Before inference, 164 Reader backend tests, 48 Studio tests, 12 frontend unit tests and 22 mocked Firefox scenarios passed. The Reader model switch was tested with mocked responses, including preservation on rejection. The standalone model checks used the four supplied headline and excerpt pairs with a read-only glossary and no Miniflux access. Each model passed structural and numeric validation on its first attempt for each pair. The checks did not save article results or update ratings.

| Case | Qwen seconds | Tencent seconds |
|---|---:|---:|
| Game sequel | 0.62 | 0.57 |
| Christmas clubs | 0.40 | 0.36 |
| Council details | 0.49 | 0.48 |
| Settlement | 0.42 | 0.41 |

These are single generation measurements excluding model startup. Tencent incorrectly inferred causation from a time reference in the Christmas excerpt. Validation cannot guarantee semantic accuracy. Qwen preserved the temporal relationship. These measurements exclude the separate live audit below.

### Phase 3D.12 live read-only audit

The dedicated dev account (ID 3) had 105 articles at audit time. The Reader compared the current headline and excerpt fingerprints with active validated translations. It found 102 matching translations, three missing and zero outdated. Qwen filled one directly. Two required reviewed, equivalent English wording for a Roman numeral and a mixed ratio. Both were saved against the original source with normalized-source provenance. Local generation took 403, 595 and 601 ms respectively. These are individual successful calls and exclude earlier failures, review, loading and network overhead.

The final scan found 105 current translations (104 Qwen and one Tencent), zero missing and zero outdated. Miniflux requests were GET-only. Each before/after comparison matched article IDs and individual states, with 104 unread, one read and ten starred. This snapshot measures coverage of headlines and excerpts, not semantic accuracy or future arrivals. The 103 articles recorded at 3D.9 were an earlier snapshot.

### Phase 3D.13 local verification

Studio normalizes selected numbered titles and part-to-whole phrases in the inference prompt. The Reader retains the original source fingerprint. Canonical Roman numerals I through XXXIX are recognized in supported contexts, with single-letter forms restricted to explicit labels such as Chapter. Mixed ratios such as four out of 10 are checked in Chinese denominator-first wording, slash notation and explicit tenths. Reversed ratios and lost upper limits in expressions such as up to 50p fail validation. This is not a general math parser.

The 164 Reader backend tests and 82 Studio tests passed. Isolated Qwen accepted all six regression articles on the first attempt in the final run, including both previously manually normalized examples. No live checks or cache migration were performed. Install news_numbers.py alongside the updated Studio modules. Restart Translation Studio and serve the rebuilt Reader frontend together to activate the new version. Existing translations and recordings remain in place.

The final six-case run used original wording without manual substitutions. The two previously blocked cases measured 0.49 seconds for the numbered title and 0.54 seconds for the ratio in separate warm checks. The ratio result retained both the Chinese tenths expression and the upper limit in pence. These timings exclude startup and are not throughput estimates. The frontend passed 12 unit tests, type checking and its production build. After restart, Studio reported ready with policy 3D.13, Reader health returned HTTP 200 and Firefox showed v3D.13 on the signed-out page. Phase 3D.13 used no Miniflux requests.

### Reproducing the standalone Studio changes

The [cumulative Studio patch](translation-studio-3D.13.patch) targets the separate pre-3D.11 Translation Studio with policy 3B.1. It contains only the changes to eight Python source and test files. It requires the existing Studio installation and its local dependencies. Skip this patch on the already updated PC.

From the pre-upgrade Studio directory, back up the code, stop Studio and check the patch before applying it. Use a clean matching baseline. If the check fails, stop and compare the installed revision.

~~~powershell
git apply --check ../news-intelligence-reader/docs/translation-studio-3D.13.patch
git apply ../news-intelligence-reader/docs/translation-studio-3D.13.patch
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
~~~

A clean replay against backed-up sources matched all eight installed files after line-ending normalization and passed 82 mocked Studio tests. Use LF line endings for the patch. For rollback, restore the previous paired Reader and Studio sources, rebuild the frontend and restart both services. Keep the data directories in place.

## Failed translations category · activated in v3H.23

See [Studio fixes and verified recoveries](RELEASES_3H23_25.md#studio-fixes).

Open **Categories → Failed translations** to review unresolved translation attempts across all feeds for the signed-in account. The sidebar count updates after a translation queue drains and every 20 seconds while the tab is visible. Open the category or use Refresh to check immediately. Each page shows up to ten entries, newest failures first. Retry translation uses the normal Reader translation service. A successful translation or restored version removes the failure. An updated source clears its old failure when the Reader next encounters it.

Tracking starts when this build runs. Earlier browser-only errors cannot be reconstructed. Unattempted articles, cancelled jobs and failed regeneration of an already usable translation are excluded. The Reader adds a local SQLite table per translation workspace on first use. It stores the article ID, source fingerprint, timestamp and Reader error message. Article details use the authenticated entry endpoint. No Miniflux category is created. Older builds ignore the extra table. Clearing the translation cache also clears its failure index.

Offline acceptance uses the synthetic playback server on port 8096. Build from frontend with `npm.cmd run build -- --mode playback --outDir ../.tools/failurepreview` and run `node failed-translations.cjs`. The test substitutes the failure list and retry response in the browser. The API tests cover persistence, isolation, pagination, stale sources and recovery.

## Magnificent 7

Completed as a Translation Studio follow-up to Reader v3H.25. The headline used “Magnificent 7” and the excerpt used “Magnificent Seven”. Treating the digit and the written number differently caused equivalent Chinese stock-group names to fail numeric validation.

- [x] Recognize both English forms and aliases such as 七巨头, 7巨头 and 七大科技股 in stock-related contexts. Continue checking other numbers independently.
- [x] Apply the [stock-group patch](translation-studio-stock-group.patch) after the [calendar patch](translation-studio-calendar.patch). Reversing and reapplying the patch in an isolated copy reproduced the installed validator and test file. All 138 offline Studio tests passed, including 16 stock-group cases covering aliases, wrong group sizes, unrelated uses, percentages and years.
- [x] Restart only Translation Studio on port 8881 and verify readiness. Match article 6603 to its original title and excerpt by fingerprint. No earlier translation existed for that article.
- [x] Verify the local Qwen3-8B result. The translation used 七巨头, preserved Apple +25.8% and Amazon +16.8%, and retained the comparison between 2025 and 2026.
- [x] Save one translation and remove its matching failure in one transaction. Reopen the cache and confirm the result is active, current and absent from Failed translations. All 249 pre-existing translation rows in the affected workspace and all 553 recording checksums matched the pre-repair state.

The Reader stayed running on port 8080. These counts refer to the repair, which took place after the original v3H.25 activation snapshot.

## v3H.28

Completed on 1 January 2027 (Sydney). This release applies to the standalone Translation Studio. The Reader retains its v3H.26 version label.

### Verification checklist

- [x] Run the isolated Studio suite before local inference. All 228 tests passed, including 11 new cases covering valid equivalents, incorrect scales and ranks, swapped units, missing terminology and bounded recovery.
- [x] Verify the five supplied examples with local Qwen3-8B. Four passed on the first attempt. The Sydney excerpt omitted the destination twice. On the third attempt the retry used the approved glossary translation in the input for that field and validated the assembled result against the original English.
- [x] Back up the previous Studio source, restart only the loopback service on port 8881, and confirm readiness and matching source files after the retries.
- [x] Retry only the five matching entries in the production Reader. The affected account went from five unresolved translations to zero. Refresh confirmed the empty list. No successful translations or recordings were selected for regeneration.

| Example | Local verification |
|---|---|
| Snopes, scaled count | 26K became 26,000 and retained the “more than” qualifier. |
| Snopes, wedding | 首次 expressed the first occurrence and the 30-year interval remained intact. |
| Sydney Morning Herald, destination | The recovered excerpt included 悉尼 and 14,000 kilometres. The headline preserved 40 kilograms. |
| Visual Capitalist, apartment | 90 m² and 969 ft² retained their respective units. The translation preserved 13.4 and 36.6 years. |
| Financial Times, ranking | The validator accepted 第四 before a closing parenthesis and preserved 2026 in the title. |

The [companion patch](translation-studio-3H28.patch) contains the four Studio source changes and the synthetic regression tests. It was applied to a temporary copy of the pre-update source and compared with the installed files. For a separate installation, run `git apply --check` with the patch path from the matching Studio directory before applying once. The Reader image does not install this patch. No database migration is required.
