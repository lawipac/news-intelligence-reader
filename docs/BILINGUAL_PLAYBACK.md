# Phase 3D · Bilingual listening review

Stages 3D.1–3D.8 use synthetic articles exclusively. Phase 3D.9 passed in a temporary read-only dev instance. Phase 3D.10 enabled the local Reader for verified dev ID 3. Phases [3D.11–3D.13](TRANSLATION_REVIEW.md#phase-3d11-through-3d13-completion) completed translation recovery and validation. See [Phase 3E bilingual preparation](BILINGUAL_PREPARATION.md) for scheduling.

## Language controls

The following checks passed in the mocked Firefox bilingual suite. They apply to the global controls when Mandarin audio is available.

- [x] **v3E.14** Choose 中文 or EN and check the corresponding listening mode. Press B from EN to select 双语 and English → Mandarin.
- [x] **v3E.15** Change the listening selector beside **Play All**. English selects EN and Mandarin selects 中文. Both bilingual orders select 双语 without reversing the requested order.
- [x] Select Mandarin → English, then click 双语 again to return to English → Mandarin. Changing the display previously let the track finish. The updated controls below supersede this behavior.
- [x] Change the global language during playback. The bar switches immediately at the same article. A different track starts at zero. A matching track keeps its position. Paused and stopped queues stay silent. An empty queue loads all matching articles at index zero, respecting order and limits.
- [x] Close the bar with × to stop audio and clear the saved queue, just like Shift+X. Reloading must not offer that queue again. Use Stop to retain your position.

## Running the sample

The English Studio on 8880, Translation Studio on 8881 and Mandarin Studio on 8882 run on loopback. The sibling Mandarin service needs the Phase 3D Reader API. Its private reader.key differs from the audition access key. Only the Reader backend reads the private keys. Do not copy them into frontend settings.

From the Reader repository root in PowerShell, with port 8082 free, run

~~~powershell
Set-Location frontend
npm.cmd run build -- --outDir ../.tools/dist3d
Set-Location ..
.\backend\.venv\Scripts\python.exe backend\sample_bilingual.py
~~~

Open [the sample Reader](http://127.0.0.1:8082/) with the existing Reader password. The launcher imports the login hash only, overrides the data directory and turns off live reads, writes and live translation. This build is separate from frontend/dist. Do not run the normal Reader for this test.

## Listening checklist

- [ ] Check the [language controls](#language-controls) on the current build.
- [ ] In **Audio settings**, try 0.9× English playback and 1× Mandarin. Listen for a natural transition after the headline and excerpt. The additional language and article pauses default to 800 and 1,200 ms. Playback controls apply immediately. Save provider and synthesis preferences explicitly.
- [ ] In **Mandarin**, preview Kokoro zm_yunyang. Qwen remains experimental, requires synthesis speed 1 and may be slower than playback. Cached tracks retain the voice used to create them.
- [ ] Try a single article, then **Play All**. Verify the current language accent, article visibility and manual scrolling. Each queue position represents one article. If reading mode hides the spoken text, use the player language badge.
- [ ] Space pauses or resumes. Alt+J / Alt+K switch languages within an article. Shift+J / Shift+K move between articles. The language badge restarts a track. Shift+X clears the queue.
- [ ] Try a temporary listening order or regenerate an individual language through **Queue actions** on an article. A replacement takes effect on the next play. Changing the translation selects a separate Mandarin track. Restoring that translation can reuse its previous track while it remains in cache.
- [ ] Reload during Mandarin playback. Resume explicitly and verify the language and position. A changed recording starts at zero. Switch order during playback to hear the current track finish without repeating a completed language.
- [ ] Compare continuing after a missing language with **Require both languages**. Three consecutive failures for the same language block playback. Check the queue warning and retry. Listening does not change read or starred status.

**Prepare** still manages English batches. Bilingual playback automatically requests missing translations, the second language and upcoming articles. The separate [3E review build](BILINGUAL_PREPARATION.md) adds scheduled bilingual preparation and a batch dashboard.

## Implementation and rollback

The standalone Studio accepts only authenticated backend requests to /v1/health, /v1/capabilities, /v1/revision and /v1/synthesize. The service normalizes text locally, uses an allow-listed model and speaker, returns WAV bytes and discards the transient file. Audition samples and votes remain separate. The Reader resolves text from its own projected article and active translation, limits response size and validates PCM before publishing.

The Mandarin adapter requires the audio and translation gates and READER_MANDARIN_ENABLED. Live operation requires the verified development identity and the persistent dev flag below. The separate READER_VERIFY_DEV_MANDARIN option is restricted to read-only verification with no writer. The browser receives no provider key. The Reader shares the existing dispatcher and cache budget. English signatures are unchanged. Mandarin signatures include article, translation ID, source and translated text digest, and headline setting. Older versions remain subject to ordinary disk pressure and explicit clearing. Provider, voice and speed are recording metadata. A failed regeneration retains the previous clip. Playback position stores language, order, completed languages and recording ID alongside the original cursor.

Stop the sample process to roll back. Its data lives under data/bilingual-review, separate from prior samples and live data. No database migration or production configuration change is needed. Preserve the whole sample directory if retaining review progress. Use the earlier sample launcher with its own library for English-only review.

## Test method

Run mocked tests first. The backend uses pytest with synthetic sources and HTTP mocks. Frontend checks include type checking, lint, Vitest, Vite and Playwright. The mock browser servers require free fixture ports. The Studio uses its own temporary data and fake waveforms for tests.

For local endurance verification only, start the launcher with **--endurance** instead of normal review. It uses a temporary library, a synthetic-only fixture password and 150 generated entries. In another terminal run **node frontend/bilingual-endurance.cjs**. Allow four 900-second playback windows plus startup. The optional **--smoke** flag runs four 40-second checks. Stop the test launcher before restarting the password-protected review instance.

## Windows results

Mocked checks passed for 162 Reader backend tests, 12 frontend unit tests, 22 browser scenarios and 13 Studio tests. The browser suite ran on isolated ports with the sample build, retaining the two older local sample servers. Type checking, lint and build passed.

The Firefox endurance run on the RTX 5070 started at 05:27:51 Sydney time on 26 December 2026. All four windows ran for at least 900 seconds. The final in-progress track at each cutoff was stopped deliberately. Overhead is measured between ended and playing events after subtracting the configured pause. Bilingual rows combine both kinds of transition.

| Order | Starts | Finished tracks | Median overhead | p95 | Maximum |
|---|---:|---:|---:|---:|---:|
| English | 60 | 59 | 51 ms | 67 ms | 74 ms |
| Mandarin | 71 | 70 | 62 ms | 79 ms | 84 ms |
| English → Mandarin | 63 | 62 | 71 ms | 86 ms | 105 ms |
| Mandarin → English | 63 | 62 | 69 ms | 85 ms | 90 ms |

There were 253 completed tracks, zero media errors, zero browser script errors, zero observed language-order mismatches and no stall reaching the 60-second watchdog. One expected unauthenticated session check returned 401 before login. The Windows server logged two socket resets without observed playback interruption. The temporary cache held 141 recordings totaling 84,300,204 bytes. Recorded cache job hits had a 4.67 ms median and 5.93 ms p95. These timings exclude browser decoding and standalone provider startup.

During 30-second sampling, device-wide GPU use ranged from 5,036 to 11,216 MiB. Reader working set ranged from 70 to 76 MiB and Mandarin API working set from 127 to 128 MiB. These process measurements exclude model subprocesses. No Linux, production or live account claims follow from this run.


## Follow-up verification

The hour began before final refinements to gap pausing, queue indicators, settings layout and preparation priority. A subsequent 40-second run in each mode passed with 10 finished tracks and no media, script or order failures. Separate synthetic checks verified independent English and Mandarin regeneration, preservation after a voice change, preview audio, restoration of the original recording after translation replacement and unchanged read and star flags. A Firefox inspection found and corrected inherited sidebar styles on the settings section buttons. The review server was then launched with the owner login and separate persistent sample library.

## Phase 3D.9 · Live read-only verification

The temporary Reader required the approved origin, verified username dev and ID 3, explicit read-only configuration, disabled writes, no writer, both dev audio and translation gates, and process-only Mandarin verification flags. A request hook admitted only HTTPS GET requests to the configured Miniflux API. The browser used a temporary session and isolated library. No permanent enablement occurred during 3D.9.

Firefox played two dev articles across all four listening modes. It verified both automatic language transitions by seeking near the end of each first track, manual switching via the player and Alt+J, and changing language order during playback. Reload preserved both queued article IDs in order and did not start playback automatically. Explicit resume continued the same Mandarin recording at 2.45 seconds, matching the saved position.

All four repeat requests returned the same recording IDs as cache hits. Separate forced replacements took 146.4 ms for Mandarin and 128.1 ms for English in the Reader audio jobs, excluding translation and browser playback. Each replacement changed only the intended recording and was reused on the next request.

All 22 Miniflux requests were GETs. Full paginated snapshots matched by ID, read state and starred flag before and after. Both contained 103 articles, 102 unread, one read and 10 starred. No membership, read or star differences were observed. Ordinary authentication timestamps and server logs may have changed.

## Phase 3D.10 · Local dev enablement and rollback

The [ordinary Reader](http://127.0.0.1:8080/) now supports Mandarin after an authenticated connection verifies the pinned Miniflux origin, username dev and account ID 3. Both existing audio and translation gates must pass. The supported interactive writer must belong to the same Reader and account. The voice feature grants no additional upstream write capability. Read and star actions remain explicit.

Keep the three local Studios running. The separate Mandarin installation must include its private Reader API on loopback port 8882. Its code and private files are outside this repository. In the ignored local .env retain the existing verified dev audio and translation settings and configure the following values using the actual key file path.

~~~dotenv
READER_MANDARIN_ENABLED=true
READER_DEV_MANDARIN=true
READER_MANDARIN_KEY_FILE=/path/to/mandarin-tts-service/data/reader.key
~~~

Use an absolute path with forward slashes on Windows. Never put the key itself in frontend variables. Build with `npm.cmd run build` in frontend. From backend start `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log`. Refresh the tab and sign in again after a restart. To disable live Mandarin, set READER_DEV_MANDARIN=false, leave the temporary verification flag unset and restart. Existing files stay on disk.

Closure checks passed for 164 backend tests, 12 frontend unit tests and 22 mocked Firefox scenarios, plus lint, type checking and the production build. The mock browser suite ran on isolated ports. A disposable session checked the installed interactive configuration, rejection before verification, account identity, Studio readiness and default voice using only Miniflux version and identity GET requests. The restarted process passed health and anonymous access checks and served the exact built JavaScript. No account state was changed by the activation checks.
