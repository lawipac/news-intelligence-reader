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

The browser orders work by explicit request, focus, playback, visibility, look-ahead and batch. The backend deduplicates in-flight requests, bounds pending work and uses the same non-preemptive dispatcher as English synthesis. Playback and immediate audio preparation take priority. Cached audio bypasses model admission. The 30-second Reader deadline includes the dispatcher wait. Studio validation permits one stricter retry and no automatic provider switch. Users can retry after recovery. The checks reduce formatting and numeric errors but do not establish semantic correctness.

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
