# News Intelligence Reader

## Phase 3K completed · Reader v3K.16

At [news.lawipac.com](https://news.lawipac.com), choose **Create account** and verify your `@lawipac.com` email with a six-digit code. Existing users can sign in as before.

### Phase 3K achievements and checklist

- [x] Restrict registration to the exact email domain and let administrators close or reopen signup.
- [x] Create a standard Miniflux account after verification and sign the new user in automatically.
- [x] Offer seven categories and 19 starter subscriptions without copying another reader’s history.
- [x] Request one initial refresh and display arriving articles automatically.
- [x] Keep the audio bar closed after clearing the queue, with a separate retry if saving fails.
- [x] Verify the [live registration workflow](docs/REGISTRATION.md) and [production deployment](deploy/VERIFICATION.md#phase-3k-production-verification).

The [offline registration review](docs/REGISTRATION.md#local-commands) uses synthetic accounts and a mock inbox.

## Phase 3I completed · Initial production deployment of Reader v3H.26

[Open the Reader](https://news.lawipac.com) and sign in with your Miniflux account. Use [private Miniflux administration](https://news-miniflux.lawipac.com) from an authorized network. The public hostname serves the Reader API only.

### Phase 3I achievements and checklist

- [x] Package the Vue frontend and FastAPI backend in one Linux AMD64 image. Keep all three AI Studios separate.
- [x] Migrate the Windows data, verify recovery and keep the Windows Reader stopped to avoid competing schedulers.
- [x] Enable repository-scoped Gitea CI, versioned publication, signed automatic updates and tested rollback.
- [x] Restrict both proxy paths, switch the public origin and verify TLS and browser sign-in forms over IPv4 and IPv6.
- [x] Verify dev authentication, profile access, translated text, bilingual playback and sign-out. Confirm unchanged read and star states on the tested page.

See [production operations](deploy/README.md), [live results and remaining checks](deploy/VERIFICATION.md) and the [roadmap](docs/ROADMAP.md). Phase 4A awaits separate approval.

## Phase 3I.12D.3–4 · Offline runner kit

The [ubuntu-dev runner kit](deploy/runner/README.md) includes installation, policy, verification and retirement helpers. [Offline results](deploy/runner/VERIFICATION.md) cover simulated host provisioning and the synthetic Reader Docker drill.

Phase 3I.12D.8A activated the [repository-only runner](deploy/runner/ubuntu-dev/README.md). The synthetic isolation workflow passed.

## Phase 3I.12D.9 · Reader CI

[Gitea Actions](.gitea/workflows/reader.yml) checks pushes to main on ubuntu-dev. The [offline build dispatcher](deploy/ci/README.md) runs automated tests and builds a local Linux AMD64 image tagged by commit after a non-root smoke check.

## Phase 3I.12D.10 · Registry publication

Successful main builds publish a version and full commit tag under `git.lawipac.com/lawipac/news-intelligence-reader`. The publisher verifies a digest pull before reporting success. See [retention and rollback](deploy/ci/PUBLICATION.md).

## Phase 3I.12D.11A–M · Private deployment

The [deployment agent and acceptance checklist](deploy/agent/README.md) cover signed release handoff, automatic update policy, listening-aware deferral, monitoring and rollback. The News VPS runs the migrated Reader on loopback behind two restricted listeners. A one-time automatic update and controlled rollback passed. The Windows Reader remains stopped. Eligible successful Gitea main builds now update production automatically. GitHub mirrors the source.

## Phase 3I.12A · Linux AMD64 deployment review

Package 1.0.1 adds the network-specific installation guide and separate review, private overlay and SSH-only Compose configurations.

The [deployment directory](deploy/README.md) contains the Reader image build, Compose project, [installation steps](deploy/INSTALL.md), private Traefik examples, [migration](deploy/MIGRATION.md), backup and rollback tools. The v3H.26 accounts build runs in one container. Miniflux, PostgreSQL and all Studio processes remain separate. See the [verification record](deploy/VERIFICATION.md) for coverage and operational follow-up. Generated release files are local and excluded from Git.

## Phase 3H completed · Reader v3H.26 and Mandarin Voice Studio v3H.30.10

### 3H.29 and 3H.30 achievements and checklist

- [x] **3H.29** Compare 120 synthetic recordings across four approaches. Benchmark native MeloTTS-Chinese on CPU and GPU and record 29 saved preferences.
- [x] **3H.30** Complete the 30-passage follow-up. Melo won 15 of 18 decisive votes. English letter names won all four API and GPU comparisons.
- [x] **3H.30.9–10** Verify read-only dev playback and deploy Melo with whole-briefing Yunyang fallback in `7e5c117`. Preserve Alice UK and existing recordings.

See [listening results, benchmarks and production verification](docs/MANDARIN_VOICE.md#3h29-and-3h30--completed).

### v3H.28 · Translation Studio completed

- [x] Validate scaled counts, ordinal numbers, punctuation and area or volume units. Retry missing glossary terms in the affected field.
- [x] Pass 228 mocked tests, verify five supplied examples with local Qwen3-8B and restart Translation Studio on port 8881.
- [x] Resolve all five reported failures in the affected account. See [translation verification and regression tests](docs/TRANSLATION_REVIEW.md#v3h28).

### v3H.26 achievements and checklist

- [x] Activate the per-account **Meaningless** category on port 8080 for all users. Skip translation and all narration for empty feed stubs.
- [x] Verify both affected entries in the live interface, confirm their subsequent absence upstream and clean up only the corresponding Reader records.
- [x] Record the Translation Studio numerical validation fixes and the [verification results and maintenance procedure](docs/RELEASES_3H26_27.md).
- [x] Verify the **v3H.27 limitation**. Miniflux 2.3.5 cannot delete individual articles via REST. **Delete from Reader** remains local. No permanent deletion feature shipped.

### v3H.23–v3H.25 achievements and checklist

- [x] **v3H.23** Continue Play All beyond one queue, retire fully played rows at page turns and clear a completed queue when leaving the view. Add a 350 ms Mandarin Kokoro headline pause and a per-account Failed translations category with retry.
- [x] **v3H.24** Add a frosted audio bar, a 25% default tint, a 0–100% slider under Audio settings → Playback and a highlighted Save preferences button.
- [x] **v3H.25** Press **/** to search original English articles, including read history. Save up to 20 numbered searches per account with full tooltips, last result counts, removal and Undo.
- [x] **Studio fixes** Correct English regnal ordinals and validate translated titles, abbreviated counts, upper limits, dates and decades. Resolve five failed translations and regenerate only the requested Alice UK recording.
- [x] **[Magnificent 7 translation fix](docs/TRANSLATION_REVIEW.md#magnificent-7)** Recognize the stock group in English and Chinese, preserve independent checks on percentages and years, and recover the affected article. All 138 offline Studio tests passed.
- [x] **Activation** Verify all three builds on [port 8080](http://127.0.0.1:8080/) for eligible accounts, compare backups and complete the dev-only live search audit.

See [release checks and limitations](docs/RELEASES_3H23_25.md), [search controls](docs/MANAGEMENT_REVIEW.md#saved-history-searches) and [build instructions](docs/MANAGEMENT_REVIEW.md#rebuild-and-restart).

### Playback achievements and checklist

- [x] **v3H.22** activated on [port 8080](http://127.0.0.1:8080/) for all eligible Miniflux users. Refresh older tabs to load the new player.
- [x] Play All preserves the displayed order of matching articles and loads upcoming pages. Smart Follow returns to the next article after manual scrolling. Press **L** to return immediately.
- [x] Completed the 500-article synthetic run and verified the live transition from position 30 to 31 on dev. Restored both read states and verified every original read and star value.
- [x] Verified the production build and preserved existing accounts, sessions, preferences, recordings, translations, queues and schedules.

See [verification results and rollback](docs/LISTENING.md#v3h22-live-verification-and-activation) and [offline test instructions](docs/LISTENING.md#v3h22-playback-review).

### Mandarin narration achievements and checklist

- [x] **3H.19** Fixed long mixed-language narration. Repaired nine truncated Mandarin clips and verified the 123 English and 44 unaffected Mandarin recordings.
- [x] **3H.20** Compared eight configurations across 24 loudness-matched recordings. Retained Yunyang after listening review.
- [x] **3H.21** Selected Option D from 12 Yunyang recordings. Activated 25 editable rules, draft preview and saved pronunciations in [Mandarin Voice Studio](http://127.0.0.1:8882/). Verified all 280 original audio files after activation.

See [pronunciation benchmarks](docs/MANDARIN_VOICE.md#pronunciation-benchmarks) and [dictionary instructions](docs/MANDARIN_VOICE.md#v3h21-pronunciation-dictionary).

### Subscription and account management

[Open the Reader on port 8080](http://127.0.0.1:8080/). Sign in with your Miniflux username and password. All authenticated Miniflux accounts are eligible unless suspended in Reader. Each account has a private library, media, queue and preferences. Existing Miniflux administrators can review accounts and manage Reader access and sessions.

- [x] **3H.1–3H.12** Added subscription discovery, feed and category management, OPML preview and import, public feed export, profile settings and account controls. Completed both four-hour synthetic endurance runs.
- [x] **3H.13–3H.17** Approved interface review and completed controlled subscription, identity, permission and restoration checks.
- [x] **3H.18** Verified bilingual playback and feed-scoped preparation. Activated all-account sign-in on loopback port 8080. Preserved the pre-upgrade data and retired port 8095.

See [activation, verification and rollback](docs/MANAGEMENT_REVIEW.md#permanent-activation). The earlier release notes below describe historical configurations.

## Narration and playback updates · completed on v3G.17

- [x] **Alice UK** is the default English voice (`bf_alice`). Regenerated 111 English recordings and filled two missing recordings for dev. All 113 passed verification. The 41 Mandarin files present at that point were unchanged. Saved voice selections still take precedence.
- [x] **Sterling pronunciation** now reads “£30bn takeover” as “thirty billion pound takeover” and “worth £30bn” as “worth thirty billion pounds.” Verified the corrected Alice recording by listening. Only the affected English clip was replaced. The [Kokoro Studio patch](docs/kokoro-sterling.patch) includes the rules and regression tests.
- [x] **Automatic read marking** is active on port 8080 for single-article and queue playback. Verified completion, pause and resume, seeking, manual reversal and bilingual playback with synthetic Firefox tests. No live read writes were used for verification.

In interactive mode, finishing a complete narration marks the article read using the same confirmed update as the read button. Bilingual playback requires both selected languages. Pause and resume count toward completion. Seeking past unheard audio, skipping a track, generation alone and playback errors do not qualify. The article stays visible until refresh. Use **M** or the read button to mark it unread again. Stars are unchanged.

## Phase 3G.17 completed

- [x] **3G.17.1–6** Implemented and measured account and administration improvements using synthetic services. See the [mock benchmark and limitations](docs/MULTI_USER_REVIEW.md#offline-performance-review).
- [x] **3G.17.7–7A** [Live connection diagnostics and read-only benchmarks](docs/MULTI_USER_REVIEW.md#connection-fallback-and-live-benchmarks) completed for dev and dev2.
- [x] **3G.17.8** Activated [v3G.17](http://127.0.0.1:8080/) for dev and dev2. Verified permissions and preserved both credentials and all 148 existing recordings. See [activation results](docs/MULTI_USER_REVIEW.md#activation-checks).

## Phase 3G · initial multi-user release v3G.16

[Open the Reader](http://127.0.0.1:8080/) and sign in with a Miniflux username and password. The initial release enabled only **dev** (administrator, ID 3) and **dev2** (standard, ID 4). Use separate browser profiles for simultaneous accounts. The [verification and restart guide](docs/MULTI_USER_REVIEW.md#live-activation-and-recovery) covers the live deployment. Earlier single-user instructions below describe previous releases.

- [x] **3G.1–3G.11** Reviewed the API contract and tested synthetic account access, role checks, private media, device controls and migration recovery.
- [x] **3G.12** Completed four hours with 10 accounts, 30 sessions and 478 verification cycles.
- [x] **3G.13** Owner approved the interface and workflow.
- [x] **3G.14** Verified authentication, reader-app key provisioning, reuse and recovery.
- [x] **3G.15** Verified administrator permissions and isolation with a second standard account.
- [x] **3G.16** Activated both accounts on loopback and verified all 150 dev recordings, 111 translation versions and 22 activity records against the backup.

## Phase 3 completed · v3F.15

[Open the local Reader](http://127.0.0.1:8080/). Live bilingual features remain limited to verified dev ID 3. See [verification results and the isolated review guide](docs/BILINGUAL_ACCEPTANCE.md).

- [x] **3F.1–3F.3** Reconciled bilingual controls, added on-demand service compatibility and sanitized diagnostics, and rechecked queue and language behavior.
- [x] **3F.4–3F.6** Built 100 pronunciation examples and exception previews, expanded translation validation and verified recording preservation.
- [x] **3F.7–3F.9** Added scoped failure inspection, missing-only retry, mobile checks and migration guidance.
- [x] **3F.10–3F.11** Completed offline regressions before local inference and recorded synthetic benchmarks.
- [x] **3F.12** Completed 14,401.97 seconds of preparation and Firefox playback with a midpoint restart and an injected connection failure.
- [x] **3F.13** Owner approved the interface, workflow and listening quality.
- [x] **3F.14** Verified all 110 dev articles with no read or starred changes.
- [x] **3F.15** Activated diagnostics, pronunciation previews and the v3E.16 player improvements. **×** stops playback and clears the saved queue. **Stop** keeps your place.

## Phase 3E completed · v3E.16

[Open the dev Reader](http://127.0.0.1:8080/) and choose **Prepare** beside Play All. Overview, Batches and Schedule share one bilingual preparation coordinator. Only the verified dev account has the live capability. Unattended scheduling requires explicit opt-in.

### Phase 3E achievements and review checklist

- [x] **3E.1–3E.2** Added English, translation and Mandarin readiness and additive SQLite tables for per-asset work.
- [x] **3E.3–3E.4** Added durable progress, restart reconciliation, persistent opt-in, category and age filters, hours, limits and recent check history.
- [x] **3E.5–3E.6** Added selective replacement, retry of failed stages, the preparation dashboard and focused-article indicators.
- [x] **3E.7–3E.8** Verified the shared dispatcher, storage protection, mocked failure handling, authorization and responsive UI.
- [x] **3E.9** Benchmarked local synthesis, translation, cache readiness and cached playback using synthetic articles.
- [x] **3E.10** Verified 24 scheduled cycles, 24 translations and 48 recordings in 7,200.86 seconds with a midpoint application restart.
- [x] **3E.11** Accepted Option B after comparing three approaches across 30 mixed-language samples.
- [x] **3E.12** Verified five live dev articles, 15 cache hits, bilingual playback and recovery with zero state changes across 109 entries.
- [x] **3E.13** Activated v3E.13 on port 8080 for dev ID 3. All 143 existing recordings passed checksum comparison.
- [x] **3E.14** Linked the display buttons and B shortcut to playback. EN selects English, 中文 selects Mandarin and 双语 selects English → Mandarin.
- [x] **3E.15** Linked playback back to the display. Either bilingual order selects 双语 and preserves the chosen listening order.
- [x] **3E.16** Language changes rebuild playback at the current article. With no queue, all articles start queued at index zero without autoplay. New Mandarin recordings pause at ——.

See the [sample launcher, manual checklist and performance results](docs/BILINGUAL_PREPARATION.md).

## Phase 3D completed through v3D.13 | Bilingual playback and translation reliability

[Open the local Reader](http://127.0.0.1:8080/), sign in and choose a listening order beside **Play All**. Since v3E.15, the display and listening controls update each other. English remains the initial playback mode. Mandarin defaults to Kokoro `zm_yunyang` at 1.0×. Live Mandarin is enabled locally for verified dev ID 3 only. Fresh installations default off.

### Phase 3D achievements and checklist

- [x] **3D.1–3D.2** Added authenticated local synthesis through the separate Mandarin Studio and a backend adapter that resolves article text.
- [x] **3D.3–3D.4** Linked Mandarin clips to translation versions, preserved English recordings and verified independent regeneration.
- [x] **3D.5–3D.7** Added English, Mandarin and both bilingual orders, per-language speeds, active-language highlighting, keyboard navigation and queue recovery.
- [x] **3D.8** Completed a 60-minute synthetic Firefox run with 253 finished tracks and no playback or language-order errors. Bilingual transition overhead was at most 105 ms.
- [x] **3D.9** Verified all four modes on dev using only Miniflux GET requests. All 103 article IDs, read states and stars matched before and after.
- [x] **3D.10** Enabled the verified dev configuration, rebuilt the UI and restarted the loopback Reader. Health, authentication and served assets passed verification.
- [x] **3D.11** Recognized abbreviated amounts and equivalent number forms. Added specific validation feedback and bounded retries.
- [x] **3D.12** Added named-entity handling, separate field recovery and local Tencent fallback. The dev audit reached 105/105 current translations with zero read or star changes. Two cases required manual wording adjustments.
- [x] **3D.13** Automated numbered titles and mixed ratios. Local Qwen passed all six original examples on the first attempt in the final run. Verified Studio policy and the visible Reader version after restart.

See [translation results, benchmarks and Studio upgrade instructions](docs/TRANSLATION_REVIEW.md#phase-3d11-through-3d13-completion) and [setup, rollback, tests and benchmark results](docs/BILINGUAL_PLAYBACK.md). In the 3D build, **Prepare** manages English batches. See the separate 3E review above for bilingual preparation.

## Phase 3C completed | Mandarin Voice Studio

The owner selected **Kokoro `zm_yunyang` at 1.0×** for Mandarin development. [Open the standalone Studio](http://127.0.0.1:8882/) or see [setup, measurements and acceptance](docs/MANDARIN_VOICE.md). Phase 3D integrates Mandarin playback into the Reader.

### Phase 3C achievements and checklist

- [x] **3C.1–3C.2** Evaluated providers and installed isolated Windows runtimes with CUDA and explicit CPU fallback.
- [x] **3C.3–3C.4** Verified local Qwen3-TTS 1.7B and 0.6B CustomVoice and Kokoro Mandarin on the RTX 5070.
- [x] **3C.5–3C.6** Added spoken-text normalization, pronunciation overrides, 40 synthetic samples, blind comparisons, saved drafts and continuous listening.
- [x] **3C.7** Tested mocked workflows before inference and verified synthetic WAV generation, cache retrieval and playback. Three warm `zm_yunyang` clips took 343 ms for 24.42 seconds of speech.
- [x] **3C.8–3C.9** Recorded the owner's selection, retained Qwen for later review and deferred Qwen optimization (3C.7B). The full 40-pair evaluation is optional.

## Phase 3B completed | Bilingual Reader

[Open the local Reader](http://127.0.0.1:8080/) and select **双语** for paired headlines and excerpts or **中文** for Simplified Chinese. English narration remains independent. Live translation is enabled locally for verified Miniflux dev ID 3 only. Configuration defaults off in fresh installations.

### Phase 3B achievements and checklist

- [x] **3B.1–3B.2** Authenticated loopback Studio API, account-isolated SQLite cache and version history.
- [x] **3B.3–3B.4** Three reading modes, article translation, keyboard shortcuts, manual model choice, regeneration and restoration.
- [x] **3B.5–3B.6** Background preparation, batch confirmation, cancellation, GPU scheduling and outage recovery.
- [x] **3B.7–3B.8** Mocked regression tests and 1,804-second synthetic run with 119 playback completions and no media errors.
- [x] **3B.9** Live read-only comparison across all 100 dev articles. No changes to membership, read status or stars. Qwen accepted four of five selected pairs and manual Tencent regeneration recovered the fifth.
- [x] **3B.10** Enabled dev-only translation, rebuilt the frontend and restarted the local Reader on 8080. Verified the account gate, Studio authentication, served assets, health and session protection.

See [translation setup, benchmarks and verification](docs/TRANSLATION_REVIEW.md). Warm synthetic generation measured 533 ms median and 1,188 ms p95. Cached English audio started in 17–63 ms during translation. See Phase 3D for Mandarin playback.

## Phase 3A Translation Studio

**Completed through 3A.8.** The standalone local Studio translates synthetic English headlines and excerpts into Simplified Chinese. Qwen3-8B Q4_K_M is the permanent default. Tencent HY-MT1.5-7B is available for manual regeneration. Phase 3B integrates this service into the Reader.

### Phase 3A achievements and checklist

- [x] **3A.1–3A.2** Selected two local models and installed the isolated CUDA Studio.
- [x] **3A.3–3A.5** Added both providers, glossary editing, cached versions, blind A/B comparison and weighted scoring.
- [x] **3A.6** Benchmarked both models on 100 synthetic news pairs after mocked tests.
- [x] **3A.7** Completed all 100 human evaluations. Qwen scored 4.7730/5 and Tencent 4.6665/5. Preferences were 51 Qwen, 33 Tencent, 15 ties and one rejection of both.
- [x] **3A.8** Added validation, bounded retry, historical warnings, evaluation progress and a results dashboard. Verified preservation of 224 translation versions, 100 ratings and two preference records.

Fresh validation accepted 100/100 Qwen and 94/100 Tencent pairs. Median warm generation took 261.5 ms and 264 ms respectively. Cached English playback started in 3–43 ms during inference. See the [evaluation report](docs/TRANSLATION_ACCEPTANCE.md) for category scores, timing boundaries, known semantic errors and local setup.

## Phase 2 completed | English narration and continuous playback

The Reader uses standalone local Kokoro for English headlines and excerpts. Choose **Play All** for a listening queue or **Prepare** to generate audio without starting playback. At the Phase 2 release, listening left read and starred states alone and live audio was limited to dev. The current playback rules are documented above. Scheduled preparation is off by default.

### Phase 2 achievements and checklist

- [x] **2A–2B** Standalone GPU speech service, voice audition, English normalization and pronunciation controls
- [x] **2C** [Authenticated playback](docs/AUDIO.md), global voice preferences and explicit regeneration
- [x] **2D** [Continuous playback](docs/LISTENING.md), queue editing, keyboard shortcuts, highlighting and recovery
- [x] **2E** [Background preparation](docs/PREPARATION.md), priority scheduling, voice preservation and storage limits
- [x] **2F.1–2F.5** API compatibility checks, audio diagnostics, failure recovery and 500-item queue tests
- [x] **2F.6** [Performance and endurance acceptance](docs/AUDIO_ACCEPTANCE.md) with two full-length Firefox sessions
- [x] **2F.7** Owner approved English listening quality
- [x] **2F.8** [Live dev verification](docs/MINIFLUX_API.md#phase-2f8-live-read-only-acceptance) with 94 unchanged entries, 56 upstream GETs and zero writes
- [x] **2F.9** Owner approved Phase 2 closure

### Final benchmarks

| Measurement | Result |
| --- | --- |
| Completed speech at 1× | 60 min 2.7 s across 251 articles in order |
| Transition overhead, p95 | 73 ms beyond the configured pause |
| Cached startup, p95 | 139 ms idle and 128 ms during regeneration |
| 100 short synthetic reports | 8.372 s to generate and 98 ms to reuse |
| Live cached startup | 23–80 ms idle and 39 ms during preparation |

The synthetic results come from Firefox and local Kokoro on an RTX 5070. The [acceptance report](docs/AUDIO_ACCEPTANCE.md) distinguishes browser timings from server measurements and records outliers. Upgrade the backend and frontend together. Restart the matching Reader backend and refresh the browser after upgrading. The translation integration is documented above.

## Phase 2E completed | Background audio preparation

Use **Prepare** next to Play All in the [sample Reader](docs/LISTENING.md) or after verification of the Miniflux dev account (ID 3). Choose **Prepare missing** to fill gaps without playing anything. Existing recordings keep their voices until you explicitly regenerate them. Scheduled preparation starts disabled.

### Phase 2E achievements and checklist

- [x] 2E.1–2E.3 Local timing, priority dispatch, persistent batches and recovery
- [x] 2E.4–2E.5 Preparation manager, confirmed replacement and rolling lookahead
- [x] 2E.6–2E.7 Storage Option B and optional session-bound scheduling
- [x] 2E.8 Mocked tests and [synthetic Kokoro verification](docs/PREPARATION.md)
- [x] 2E.9 [Live read-only verification](docs/MINIFLUX_API.md#phase-2e9-live-preparation) and permanent enablement for verified dev ID 3

Cached playback started in **45 ms** during background generation. All **92** live entries retained their read and starred states. Use **Shift + X** to stop playback and discard the queue without deleting recordings. [Benchmarks and storage policy](docs/PREPARATION.md)

## Phase 2D completed | Continuous listening

Play All follows the selected filter across pages. The player keeps its queue when you browse another category. Smart follow keeps the active article above the player as the queue advances. After a refresh, choose Resume listening to continue.

### Phase 2D achievements and checklist

- [x] 2D.1 Shared playback controller with cancellation and cross-tab coordination
- [x] 2D.2 Ordered, deduplicated snapshots of up to 500 matching articles
- [x] 2D.3 Persistent controls, seeking, speed, volume and keyboard shortcuts
- [x] 2D.4 Queue editing, independent highlighting and viewport-aware scrolling
- [x] 2D.5 One-article preparation, configurable transitions and failure recovery
- [x] 2D.6 Seven-day SQLite recovery and local Kokoro benchmarks
- [x] 2D.7 Live read-only Firefox verification with dev ID 3

Five live articles played continuously. The four transitions took **1,233–1,236 ms** with a 1,200 ms pause. Recovery resumed at **2.0 seconds** and all **85** entries retained their read and starred states.

[Listening guide and local benchmarks](docs/LISTENING.md) · [Live verification](docs/MINIFLUX_API.md#phase-2d7-live-queue-verification) · [Roadmap](docs/ROADMAP.md)

## Phase 2C completed | Local Kokoro narration

The Reader plays a headline and excerpt as one recording. Use the headphones for global preferences, the play icon for narration and the circular arrow to regenerate without starting playback. Audio is enabled locally for the verified Miniflux dev account (ID 3). A separate synthetic launcher is available. New installations default to audio off.

### Phase 2C achievements and checklist

- [x] 2C.1 Connected the Reader backend to standalone loopback Kokoro with enhanced English narration.
- [x] 2C.2 Added source-isolated SQLite metadata, private WAV storage, range requests and pronunciation-aware reuse.
- [x] 2C.3 Added a bounded generation queue, duplicate suppression, timeout recovery and safe force regeneration.
- [x] 2C.4 Added speaker, blending, speed and cache settings, individual playback and Space on focused headlines. Mixed-script narration preserves displayed article text.
- [x] 2C.5 Verified synthetic playback in Firefox with real local synthesis after mocked testing.
- [x] 2C.6 Verified live dev playback, regeneration and cache replacement with zero Miniflux writes. Confirmed the permanent account and session gate.

The live Firefox run measured **164.2 ms for generation, 20.6 ms for a cache hit and 123.4 ms for regeneration** inside the Reader worker. [Verification results and benchmark scope](docs/MINIFLUX_API.md#phase-2c6-live-audio-verification) and [setup, storage and rollback](docs/AUDIO.md).

Phase 2D builds on this player. See the [listening guide](docs/LISTENING.md).

## Phase 1B.3 — Interactive Reader · Completed

All six stages are complete. Miniflux remains authoritative for read and starred state. Interactive access is limited to the approved development account. The repository defaults keep live writes disabled.

### Achievements

The Reader confirms each change before updating the article. Read and star controls, M/S shortcuts, retained rows and local activity dates work across list and detail views. The original article arrow and O shortcut open safe publisher links in a new tab.

The live Firefox benchmark measured **294 ms to star and 287 ms to unstar** for one warm pair. The earlier screenshot showed about 2.27 seconds per request. See the [measurements and limitations](docs/MINIFLUX_API.md#phase-1b3e-performance-benchmark).

### Phase 1B.3 completion checklist

- [x] **1B.3A** Implemented explicit updates, account checks, isolated SQLite history, timeout recovery and a restricted verification sequence.
- [x] **1B.3B** Verified four controlled API writes and independently confirmed restoration.
- [x] **1B.3C** Verified four Firefox changes, operation locking, counters, timestamps and restoration.
- [x] **1B.3D** Enabled interactive dev use locally and verified the account and startup checks.
- [x] **1B.3E** Reused HTTP connections, cached identity briefly, moved history and counters off the confirmation path, refreshed affected counts and combined rapid updates. Verified live timings and restoration.
- [x] **1B.3F** Restored safe original links for all 74 visible dev entries and tested both feeds in Firefox.
- [x] Passed 119 backend tests, 9 frontend unit tests, 11 Firefox tests and 20 mocked compatibility checks. Ruff, ESLint, TypeScript and the production build passed.

See [live verification results](docs/MINIFLUX_API.md#phase-1b3-live-verification), [local configuration and recovery](docs/LOCAL.md#write-gates-and-rollback) and [performance architecture](docs/ARCHITECTURE.md#interactive-performance).

## Phase 1B.2C — Read-only Reader · Completed

### Phase 1B.2C achievements

The default Reader still uses samples. The new opt-in development mode verifies the release and dev account after local sign-in. It supports read-only browsing, plain text article blocks, Sydney dates, connection diagnostics and keyboard navigation. Refresh checks up to 90 articles to recover the reading position.

### Phase 1B.2C completion checklist

- [x] Tested access controls, identity changes, counter visibility, safe rendering and recovery using synthetic data.
- [x] Passed 81 backend tests, 5 frontend unit tests, 8 Firefox tests and all 20 mocked compatibility checks. Lint, formatting, type checking and build passed.
- [x] Verified dev identity, global and category counts, filtering, pagination and article navigation in Firefox.
- [x] Confirmed position recovery, unchanged state for two articles, mobile layout and logout.
- [x] Recorded [live dev results](docs/MINIFLUX_API.md#phase-1b2c-reader-verification) and [setup and rollback](docs/LOCAL.md#development-reader-gate). The owner approved completion.

## Phase 1B.2B — Miniflux API verification · Completed

**All 20 live checks passed** in 16 GET requests against Miniflux 2.3.5 (commit `faecfa2f`) on the development account. See the [live results and restoration record](docs/MINIFLUX_API.md#live-verification-results).

### Phase 1B.2B achievements

- Added a standalone verifier that checks the release and account before reading articles. It restricts requests to approved GET endpoints, enforces deadlines and reports sanitized results.
- Prioritized native unread counters and verified that global views respect hidden categories while category totals retain their own scope.
- Verified publication ordering, pagination, read and star filters, article timestamps and state preservation during detail reads.

### Phase 1B.2B completion checklist

- [x] Passed 65 backend tests, 5 frontend unit tests and 5 Firefox tests.
- [x] Passed Ruff lint and formatting, ESLint, TypeScript checks and the production build. The existing Starlette HTTPX test client deprecation warning remains.
- [x] Passed all 20 synthetic compatibility checks.
- [x] Verified the installed release and authenticated development account.
- [x] Resolved all six previously inconclusive live checks with approved development data.
- [x] Restored both test articles and category visibility, then compared all three against the original baseline.
- [x] Recorded the live evidence and closed the milestone with owner approval.

## Phase 1B.2A — Offline Miniflux API preview · Completed

The owner marked this offline milestone complete. The sample reader remains the default. The [read-only preview](docs/LOCAL.md#offline-api-preview) uses synthetic HTTP responses and requires no Miniflux credential.

### Phase 1B.2A achievements

- The read-only adapter allows only selected GET requests. It keeps the preview separate from interactive sample edits and SQLite activity history.
- The compatibility command reports check results, the synthetic version and the counter strategy without exposing credentials or article content.
- Scoped unread counts use cached feed counters with a bounded category fallback. The interface flags unavailable counts.
- The connection dialog identifies the mock source. Read-only icons show article status, and a failed refresh preserves the current reading pane with a warning.

### Phase 1B.2A completion checklist

- [x] Passed 32 backend tests, including authentication failures, redirect rejection, timeout recovery and counter fallback.
- [x] Passed 5 frontend unit tests and 5 Firefox tests covering desktop and mobile widths.
- [x] Passed all 11 offline compatibility checks against synthetic version 0.0.0 using feed counters.
- [x] Passed Ruff lint and formatting, ESLint, TypeScript checks and the production build. The existing Starlette HTTPX test client deprecation warning remains.
- [x] Updated the [manual preview checklist](docs/LOCAL.md#preview-acceptance), [architecture](docs/ARCHITECTURE.md) and [roadmap](docs/ROADMAP.md).
- [x] Owner marked Phase 1B.2A complete.

Phase 1B.2A used only mocked responses. The subsequent live results are recorded above.

## Phase 1B.1 — Interactive sample reader · Completed

The owner marked Phase 1B.1 complete. The Reader starts in read-only mode. Follow the [local setup guide](docs/LOCAL.md) to enable edits to synthetic articles.

### Phase 1B.1 achievements

- Read, unread, star and unstar controls sit beside the source and date. Tooltips explain each action. Confirmed changes appear in the list and detail dialog without moving articles until refresh or a view change.
- The browser title shows unread articles in the selected scope. Category superscripts and the Starred count update after confirmed actions.
- SQLite preserves verified sample activity across restarts. Article details show publication and last-read times in Sydney time, plus the star date while starred.
- The keyboard icon opens a reference for all seven shortcuts, even when shortcuts are disabled.
- Bounded waits release the interface after a stalled operation. An uncertain article can be checked without repeating its bookmark toggle.

### Phase 1B.1 completion checklist

- [x] Verified synthetic-only operation, read-only defaults and authenticated edit controls.
- [x] Passed 16 backend tests covering activity history, counts, concurrency, access controls and failure recovery.
- [x] Passed 5 frontend unit tests covering pagination, date handling, scoped counts and timeout recovery.
- [x] Passed 3 Firefox tests covering desktop and mobile layouts, shortcut help, action timestamps and lost responses.
- [x] Passed Ruff lint and formatting, ESLint, TypeScript checks and the production build. The existing Starlette HTTPX test client deprecation warning remains.
- [x] Updated the [manual checklist](docs/LOCAL.md#manual-acceptance) and [roadmap](docs/ROADMAP.md).
- [x] Owner marked the synthetic milestone complete.

Phase 1B.2 requires separate approval for live reads. Live writes remain disabled.

## Phase 1A — Local read-only reader

**Implemented and tested with synthetic data. This was the foundation for Phase 1B.1.** See the [setup guide](docs/LOCAL.md) to run the reader.

### Achievements

- Added a private owner login, expiring sessions and same-origin request checks.
- Built a responsive dark reader with dynamic categories, Unread, All articles and Starred views, manual refresh and Load more.
- Added plain-text RSS details, validated original links, Sydney timestamps and future-date labels. Opening an article leaves its status unchanged.
- Kept the adapter read-only and limited to 49 synthetic entries. The Reader has made no live Miniflux requests.

### Verification checklist

- [x] Passed 8 backend tests covering authentication, filtering, pagination, unsafe content, secret filtering and upstream failures.
- [x] Passed 2 frontend unit tests covering duplicate entries and date labels.
- [x] Passed 2 Firefox browser tests at 1366 px and 360 px, including keyboard focus restoration and retry after a failed refresh.
- [x] Passed Ruff lint and formatting checks, ESLint, TypeScript checks and the production build. The backend test client emitted a non-blocking HTTPX deprecation warning.
- [ ] Owner completes the [manual acceptance checklist](docs/LOCAL.md#manual-acceptance) and records any issues.
- [ ] Owner accepts Phase 1A.

Phase 1A covered read-only use. See Phase 1B.1 above for interactive samples.

## Original handover (historical)

Documentation-only project starter for Codex • 23 December 2026 • Australia/Sydney

## Purpose
A private, self-hosted alternative client for Miniflux, optimized for reading technology/business RSS and eventually listening to bilingual English/Mandarin news continuously. It complements rather than replaces the current Miniflux web interface, TwinRead Pro workflow or AI Worker.

**Current status:** Miniflux REST read operations were successfully exercised by the owner. No application code, infrastructure, Git repository, deployment or production changes are included in this package. Read/star mutation semantics still need instance-specific validation.

## Context carried forward
- Existing Miniflux instance: `https://news.lawipac.com`; Miniflux owns article and subscription state.
- Owner reports existing self-hosted Miniflux/PostgreSQL and AI Worker (`/opt/news-intel/ai-worker` in prior project context). Do not depend on or change that path without confirmation.
- Current browser interface uses editorial dark styling, larger headline/excerpt, subdued controls, source and relative publication time, with TwinRead Pro injecting Chinese.
- Firefox did not enumerate native TTS voices in the owner's initial test. Native browser speech is not a required dependency; server-produced audio is the preferred design.
- The API test snapshot showed 1,162 unread entries, seven categories and article metadata with content ranging from plain excerpts to HTML. Counts are historical, not current.
- A browser-embedded API credential appeared in the test output. No credential or original response dump is included here. Rotate/revoke that credential before connecting new code; coordinate the existing custom excerpt loader to avoid disruption. See SECURITY.

## Documents
| File | What to read |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Rules and guardrails for Codex |
| [REQUIREMENTS](docs/REQUIREMENTS.md) | Functional scope, priorities and acceptance tests |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Proposed topology, contracts, caching and decision log |
| [MINIFLUX_API](docs/MINIFLUX_API.md) | Evidence, safe fixtures and verification commands |
| [ROADMAP](docs/ROADMAP.md) | Phases and approval gates |
| [UI_DESIGN](docs/UI_DESIGN.md) | Layout, interaction and playback behavior |
| [SECURITY](docs/SECURITY.md) | Secret handling, authorization, safe deployment |
| [CODEX_KICKOFF](CODEX_KICKOFF.md) | Prompt for starting the implementation |
| [.env.example](.env.example) | Proposed configuration placeholders only |
| [.gitignore](.gitignore) | Exclude private config, generated build and runtime data |

## Suggested setup for Codex
1. Create a new **private** Git repository (suggested: `Biukop-Intelligence/news-intelligence-reader`; not created or verified).
2. Extract this ZIP. Copy the contents of its top-level directory into your new local checkout, including hidden files. On Windows, use Explorer or PowerShell Expand-Archive.
3. Inspect the files before committing. Do not copy the pasted API test log or a real .env into the repository.
4. Open that checkout in Codex, then paste the text from CODEX_KICKOFF.md. Agree on the proposed stack and Phase 1 scope before coding.
5. Develop against synthetic fixtures first; authorize any live validation and deployment independently.
6. Create a new dedicated API token locally only when needed and provide it via private runtime configuration, not a chat prompt.

## Proposed defaults (not approved)
Vue 3 + TypeScript, Tailwind CSS, FastAPI, SQLite for optional local metadata/cache, filesystem for audio cache, Docker Compose, same-origin deployment behind existing Caddy or Traefik, Azure Neural TTS and Azure Translator in later phases. A separate hostname such as `reader.lawipac.com` and deployment directory `/opt/news-reader` are suggestions, not established resources. No DNS or certificate work is required for Phase 1 local development.

The original handover has since been extended with the Reader and [deployment kit](deploy/README.md).
