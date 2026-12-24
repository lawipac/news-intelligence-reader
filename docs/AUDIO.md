# Local English narration | Phase 2C completed

## Dev account setup

Start the standalone Kokoro Voice Studio at http://127.0.0.1:8880. Its API must support GET /health, /v1/voices and /v1/narration/revision, POST /v1/narration/preview and /v1/audio/speech. The revision is a JSON field named revision containing the 64-character lowercase hex digest of the engine version, device and dictionary. Preview returns identity and speech returns X-Narration-ID. The Studio owns the GPU, model, normalization and dictionary. It is maintained outside this repository.

Follow the existing dev configuration in [local setup](LOCAL.md). In the ignored root .env set the following alongside the dedicated dev credential.

```dotenv
MINIFLUX_EXPECTED_USERNAME=dev
MINIFLUX_EXPECTED_USER_ID=3
READER_TTS_ENABLED=true
READER_DEV_AUDIO=true
READER_TTS_PROVIDER=kokoro
READER_KOKORO_BASE_URL=http://127.0.0.1:8880
READER_KOKORO_TIMEOUT_SECONDS=90
```

Build and launch from the Reader root using PowerShell.

```powershell
cd frontend
npm.cmd run build
cd ..\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Open [Reader](http://127.0.0.1:8080/). Audio is available only after this session verifies the pinned Miniflux version and the dev identity on https://news.lawipac.com. Both read-only and approved interactive dev modes are supported. Verification-write mode, API preview and other live accounts are excluded. Every audio route including cached files requires the verified session. Local synthesis does not update Miniflux reading state. Only the spoken text and synthesis parameters go to Studio. Listening and regeneration are explicit.

Dev audio lives under audio/news-lawipac-dev-3-v1 in the configured data directory, separate from synthetic audio. Files contain private content. To disable live audio set READER_DEV_AUDIO=false and restart the Reader. To also disable ordinary sample audio set READER_TTS_ENABLED=false. Clear eligible files in settings or archive the private directory after shutdown. The dedicated sample launcher always enables isolated sample audio.

## Synthetic review on Windows

Start the Studio with its start.ps1 if it is stopped. Build the Reader frontend with `npm.cmd run build` in frontend. From the Reader root run

```powershell
.\backend\.venv\Scripts\python.exe .\backend\sample_audio.py
```

Open [the sample Reader](http://127.0.0.1:8081/). Sign in with the existing Reader owner password. The launcher takes only the owner hash from environment or .env, disables live access and writes, and isolates local data in data/sample-review. Use Ctrl+C to stop. Use one Reader process per data directory. Do not run browser tests while this port is occupied. No migration to the existing history database is required. To roll back, stop the sample launcher and leave READER_TTS_ENABLED false. The private audio folder can be archived while stopped.

## Listening checklist

- [ ] Choose the headphone icon. Select a voice, optional same-accent blend, speed, pause and headline mode. Emma at 1× is a placeholder. Playback speed and volume are browser preferences.
- [ ] Play an article. Check title and excerpt continuity, then pause and resume. Check that status stays unread and the star is unchanged.
- [ ] Stop and play again. Check the green cached icon. P plays or pauses in the list. P retains previous article in detail. Space toggles playback on the focused headline, narration button or page. Enter still opens the headline, Esc stops in the list.
- [ ] Press Shift+P or the circular arrow. Regeneration must leave playback alone. Stop the previous version before playing the new one.
- [ ] Change voice and check the amber indicator. Check a failed regeneration offers the previous recording. With Studio unavailable, an existing matching recording can play with a freshness warning.
- [ ] Check usage and clear eligible files. Recent and active recordings have a two-minute lease renewed during playback and pause.

## Operation

Reader requires its normal session and same-origin request header for mutations. GET /api/audio/system, /voices and /preferences (all under /api/audio) expose local capabilities and preferences. PUT preferences validates speaker names. POST /api/audio/status takes up to 100 loaded IDs. POST /api/entries/{id}/audio or its /regenerate suffix starts a job for a server-resolved article. Poll GET /api/audio/jobs/{id}. GET /api/audio/{clip} serves authenticated byte ranges. POST /api/audio/{clip}/keep renews protection. GET and DELETE /api/audio/cache report or clear storage. No generation occurs on page load. English narration skips non-Latin script in the spoken copy while retaining the original article and accented Latin names. This is script filtering, not language detection. The cleaned text participates in the cache signature.

Defaults are a single synthesis worker, 20 waiting requests, 5 s connect timeout, 90 s per job after dequeue, no retry, 6500 input characters, 48 MB per WAV, 10 GB total and 30 days since access. A restart abandons jobs and removes orphaned files. Retry explicitly. The engine must serve 24 kHz PCM16 mono WAV. Cache metadata and preferences live in a separate SQLite file under audio/sample-owner-v1 in the configured data directory. Audio is private local data. No article text is stored in the index. Signatures cover article ID, mode, source and effective settings. Studio's revision hashes engine version, default device and dictionary. A changed revision triggers enhanced preview comparison on demand. Unchanged identities reuse the previous WAV. Baseline mode conservatively regenerates after revision changes. Audio files are immutable. Expiration runs at startup, during status checks and on publication. Cache leases may temporarily defer eviction.

## Checks and results

Run pytest in backend and npm.cmd run lint, typecheck, test:unit, build and test:e2e in frontend first. The ordinary suite uses mocked providers. Only after it passes, with Studio running, execute `npx.cmd --no-install playwright test --config kokoro.config.ts` from frontend. This separate Firefox test starts a temporary sample-only Reader on port 8082, bypasses .env and verifies playback, regeneration, cache identity, delivery and unchanged sample states.

One local run on 24 December 2026 measured 1246.2 ms for first generation and 255.7 ms for warm regeneration inside the worker. Three cache hits took 9.6–14.6 ms inside the worker and 46–51 ms from API request through delivery of the 765,644-byte WAV including test polling. Status for 30 articles took 9 ms. These are single-machine sample measurements, excluding browser playback startup. [Phase 2C.6 live verification](MINIFLUX_API.md#phase-2c6-live-audio-verification) passed separately. See [Phase 2D](LISTENING.md) for Play All and one-item preparation.
