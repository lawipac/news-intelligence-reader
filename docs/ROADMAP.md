# Roadmap and stage gates

## Phase 3K completed · [Restricted registration](REGISTRATION.md)

- [x] 3K.1–3K.5 · Offline Miniflux source review, domain checks, OTP storage, throttling and mocked SMTP.
- [x] 3K.6–3K.11 · Signup, verified standard accounts, starter snapshots, admin controls and recovery with synthetic fixtures.
- [x] 3K.12 · Offline packaging checks and two-hour endurance run passed with 468 accounts on the final build.
- [x] 3K.13 · Owner approved the loopback interface and workflow.
- [x] 3K.14 · Controlled SMTP delivery and isolated OTP verification passed. No account created.
- [x] 3K.15A.1 · All 19 starter feeds validated offline. 398 tests passed, including mocked partial import recovery.
- [x] 3K.15A.2–C · Read-only compatibility checks, service account exclusion and provisioning credentials staged.
- [x] 3K.15D–E · Integrated the single-recipient signup flow with mocked SMTP and Miniflux. Verified closed startup and ordinary login.
- [x] 3K.15F · Private live trial verified email delivery, OTP consumption, a standard account, automatic login and all 19 feed mappings. Trial closed.
- [x] 3K.15G · v3K.15 initial refresh and welcome workflow verified with mocks and isolated browser tests.
- [x] 3K.15H · Private trial verified one refresh, 19 subscriptions and 30 visible articles within 845 ms of completing signup.
- [x] 3K.16 · Activated exact-domain registration and audio bar save recovery in v3K.16. Verified administrator controls offline and public domain enforcement through both ingress routes.
- [x] Production acceptance · [Run 24](../deploy/VERIFICATION.md#phase-3k-production-verification) passed automatic deployment and observation. Existing accounts, credentials and recordings were retained.

Phase 1B.3A through 1B.3F are complete. See the [completion checklist](../README.md#phase-1b3-completion-checklist) and [live results](MINIFLUX_API.md#phase-1b3-live-verification). Phase 2C.1-2C.6 are complete. [Local Kokoro audio](AUDIO.md) is enabled for verified dev ID 3. [Phase 2D.1–2D.7](../README.md#phase-2d-achievements-and-checklist) are complete. [Phase 2E.1–2E.9](PREPARATION.md) is complete. Live preparation is restricted to verified dev ID 3. [Phase 2 is complete through 2F.9](../README.md#phase-2-achievements-and-checklist). [Standalone Phase 3A](../README.md#phase-3a-translation-studio) is complete through 3A.8. [Phase 3B](TRANSLATION_REVIEW.md) is complete through 3B.10 for verified dev ID 3. [Standalone Mandarin Voice Studio](MANDARIN_VOICE.md) is complete through 3C.9. [Phase 3D](BILINGUAL_PLAYBACK.md) is complete through 3D.13 for verified dev ID 3.

Phase 1B.2B is complete. See the [completion checklist](../README.md#phase-1b2b-completion-checklist) and [live verification results](MINIFLUX_API.md#live-verification-results). Phase 1B.2C is complete. See the [Reader checklist](../README.md#phase-1b2c-completion-checklist).

| Stage | Deliverable | Gate before starting / exiting |
|---|---|---|
| 0: handover | This ZIP, sanitized evidence, kickoff instructions | Delivered once verified; owner creates private repo and selects Phase 1 stack. |
| 1A: read-only vertical slice | Authenticated server proxy, dynamic categories, paginated entries, safe text extraction, responsive dark UI, test fixtures | Stack and local authentication approved. Offline tests and build passed. See [manual checks](LOCAL.md#manual-acceptance). |
| 1B.1: interactive samples | Read/star actions, SQLite history, recovery and counts with synthetic data | Completed with owner approval. All 24 tests and the build passed using synthetic data. |
| 1B.2A: offline compatibility | Read-only mock adapter, counters, sanitized report, diagnostics and refresh recovery | Completed with owner approval. All 42 tests and 11 mocked compatibility checks passed. No live validation. |
| 1B.2B: installed contract | Verify installed release, authentication, filters, visibility and counter semantics | Completed with owner approval. All 20 live checks passed and all temporary changes were restored and verified. |
| 1B.2C: live reader | Compare the local reading experience with Miniflux | Completed with owner approval. [Live dev browser verification](MINIFLUX_API.md#phase-1b2c-reader-verification) passed. Personal access requires a later decision. |
| Completed 1B.3A | Explicit state updates, recovery, history and verification tooling | Offline implementation and mock tests only. See [controls](LOCAL.md#phase-1b3a-offline-write-tests). |
| Completed 1B.3B | Controlled API test | Passed four approved dev writes and verified restoration. |
| Completed 1B.3C | Controlled browser test | Passed four approved Firefox changes and independently verified restoration. |
| Completed 1B.3D | Interactive dev use | Enabled for the approved dev account only. |
| Completed 1B.3E | Interactive performance | [Live benchmark passed](MINIFLUX_API.md#phase-1b3e-performance-benchmark). Confirmed restoration. |
| Completed 1B.3F | Original article links and O shortcut | Mock and read-only dev checks passed on both feeds. |
| 2A-2B | Standalone Kokoro Voice Studio and Narration Lab | Implemented locally. Listening preferences remain adjustable. |
| 2C.1-2C.5 | Authenticated single-article narration, native WAV caching and regeneration | Passed mocked tests and local Kokoro sample verification. |
| 2C.6 | Limited live dev-account verification | Completed with owner approval. [Live results and benchmarks](MINIFLUX_API.md#phase-2c6-live-audio-verification). Permanent dev gate verified. |
| 2D.1-2D.6 | Queue snapshots, playback, smart follow, one-item preparation, recovery | Completed with mocked and local synthetic checks. See [listening guide](LISTENING.md). |
| 2D.7 | Live dev-account queue verification | Completed with approval. [Five live articles and 85 unchanged entries](MINIFLUX_API.md#phase-2d7-live-queue-verification). |
| 2E.1–2E.8 | Preparation, preservation and storage Option B | Completed with synthetic data. See [verification and acceptance](PREPARATION.md). |
| 2E.9 | Live read-only verification and dev-only enablement | Completed. [All 92 entries unchanged](MINIFLUX_API.md#phase-2e9-live-preparation). |
| 2F.1–2F.6 | Compatibility, diagnostics, failure handling, queue stress and local benchmarks | Completed. [Synthetic acceptance report](AUDIO_ACCEPTANCE.md) |
| 2F.7 | Owner review | Listening quality approved |
| 2F.8 | Dev read-only acceptance | [Passed with all 94 entries unchanged](MINIFLUX_API.md#phase-2f8-live-read-only-acceptance). |
| 2F.9 | Phase 2 closure | Approved and completed. See [final benchmarks](../README.md#final-benchmarks). |
| 3A.1–3A.8 | Standalone local Translation Studio | Complete. [Evaluation and benchmarks](TRANSLATION_ACCEPTANCE.md) support Qwen3-8B as primary and Tencent as a manual alternative. |
| 3B.1–3B.8 | Reader translation integration | Complete. [Synthetic review and benchmarks](TRANSLATION_REVIEW.md). |
| 3B.9–3B.10 | Read-only dev verification, then enablement and closure | Complete. [Live results](TRANSLATION_REVIEW.md#live-verification-and-enablement). |
| 3C.1–3C.9 | Standalone Mandarin synthesis, benchmarks and listening review | Complete. [Kokoro zm_yunyang selected](MANDARIN_VOICE.md). Qwen optimization deferred. |
| 3D.1–3D.8 | Mandarin integration, version-linked audio and bilingual playback | Synthetic implementation and 60-minute endurance run complete. [Review checklist](BILINGUAL_PLAYBACK.md). |
| 3D.9 | Live read-only dev verification | Passed. All 103 article states matched. |
| 3D.10 | Permanent enablement and closure | Complete for verified dev ID 3. [Checklist](../README.md#phase-3d-achievements-and-checklist). |
| 3D.11 | Numerical validation and error reporting | Complete. Local settlement example passed. |
| 3D.12 | Contextual recovery and local fallback | Complete. Dev coverage reached 105/105 with unchanged read and starred states. |
| 3D.13 | Roman numerals and mixed ratios | Complete. Six local cases passed. [Verification and benchmarks](TRANSLATION_REVIEW.md#phase-3d11-through-3d13-completion). |
| 3E.1–3E.8 | Scheduled bilingual preparation, batch recovery, dashboard and regression tests | Implemented and tested offline. [Architecture and review checklist](BILINGUAL_PREPARATION.md). |
| 3E.9 | Synthetic verification with the three local Studios | Passed. [Benchmarks](BILINGUAL_PREPARATION.md#verification-and-measurements). |
| 3E.10 | Two-hour unattended test | Passed after 7,200.86 seconds. All 24 articles prepared. |
| 3E.11 | Interface and workflow review | Complete. Owner selected English phoneme injection for Mandarin Kokoro. |
| 3E.12 | Live read-only verification | Complete. [GET-only dev verification](BILINGUAL_PREPARATION.md#live-verification-and-activation) passed. All 109 article states unchanged. |
| 3E.13 | Dev enablement and closure | Complete. v3E.13 active for dev ID 3. All 143 recordings preserved. |
| 3E.14 | Display to playback | Complete. Display buttons and B select the listening mode. |
| 3E.15 | Playback to display | Complete. Both bilingual orders select 双语. [Verification checklist](BILINGUAL_PLAYBACK.md#language-controls) |
| Completed 3E.16 | Player close, queue language changes and Mandarin dash pauses | Included in v3F.15. |
| Completed 3F.1–3F.9 | [Bilingual acceptance](BILINGUAL_ACCEPTANCE.md), diagnostics, recording safety and portability | Activated for dev ID 3. |
| Completed 3F.10–3F.11 | Offline regression and local benchmarks | Passed with synthetic articles. |
| Completed 3F.12 | Four-hour endurance | Passed 48 cycles with 104 recordings and 1,219 completed tracks. |
| Completed 3F.13 | Interface, workflow and listening review | Owner approved. |
| Completed 3F.14 | Dev read-only verification | 110 articles, zero read or star changes. |
| Completed 3F.15 | Phase 3 completed | v3F.15 active for dev ID 3. |
| 3G.1–3G.11 | [Synthetic multi-user integration](MULTI_USER_REVIEW.md), role inheritance, isolated media, fair scheduling, devices, read-only directory and migration rehearsal | Completed with synthetic accounts. |
| 3G.12 | Four-hour multi-user endurance run | Passed 478 cycles and 2,390 media downloads across 30 synthetic sessions. |
| 3G.13–3G.16 | Owner review, separately approved live account tests and activation | Complete. Owner accepted the workflow. Verified key recovery, roles and isolation and activated v3G.16 for dev and dev2 only. |
| 3G.17 | [Account and administration performance](MULTI_USER_REVIEW.md#offline-performance-review) | Completed through 3G.17.8. Activated v3G.17 on port 8080 and verified both accounts, access boundaries and stored data. |
| Alice UK | Default English narration and dev library regeneration | Completed. Verified 113 English recordings with bf_alice. |
| Sterling pronunciation | [Standalone Kokoro rules and tests](kokoro-sterling.patch) | Completed. Verified the regenerated £30bn headline by listening. |
| Playback completion | Automatically mark fully played articles read in interactive mode | Completed and activated on port 8080. Verified completion with synthetic playback and checked deployed assets. No live test writes. |
| 3H | [Subscription and account management](MANAGEMENT_REVIEW.md#permanent-activation) and [Mandarin narration](MANDARIN_VOICE.md#3h29-and-3h30--completed) | Complete through 3H.30. Reader v3H.26, Translation Studio v3H.28 and Mandarin Voice Studio v3H.30.10. |
| 3H.22 | [Continuous playback and viewport tracking](LISTENING.md#v3h22-playback-review) | Completed. Passed 500 synthetic articles and the live dev pagination check. Restored the original states and [activated on 8080](LISTENING.md#v3h22-live-verification-and-activation). |
| 3H.23 | [Continuous queues, Mandarin pause and failed translations](RELEASES_3H23_25.md#v3h23) | Complete. Verified 517 consecutive synthetic articles and activated for all accounts. |
| 3H.24 | [Glass audio bar](RELEASES_3H23_25.md#v3h24) | Complete. Verified the default, preview, cancel, save and reload. |
| 3H.25 | [Numbered search categories and live verification](RELEASES_3H23_25.md#v3h25) | Complete. Verified history, paging and counts. All 129 dev article states matched. [Studio fixes](RELEASES_3H23_25.md#studio-fixes) verified separately. The [Magnificent 7 follow-up](TRANSLATION_REVIEW.md#magnificent-7) is complete. |
| 3H.26 | [Meaningless articles and translation reliability](RELEASES_3H26_27.md) | Complete. Activated for all accounts. Verified two stubs and preserved unrelated Reader data. |
| 3H.27 | [Permanent removal and manual maintenance](RELEASES_3H26_27.md#manual-maintenance) | Blocked by Miniflux 2.3.5 REST. Compatibility review complete. No upstream delete control released. |
| 3H.28 | [Translation validation and glossary recovery](TRANSLATION_REVIEW.md#v3h28) | Complete. Activated on port 8881. All five selected live retries succeeded and the refreshed failure list was empty. |
| 3H.29 | [MeloTTS audition](MANDARIN_VOICE.md#listening-results) | Complete. Four variants, 120 recordings and [CPU/GPU benchmarks](MANDARIN_VOICE.md#performance-benchmarks). |
| 3H.30 | [Mandarin default and fallback](MANDARIN_VOICE.md#verification-and-release-checklist) | Complete. MeloTTS primary, Yunyang fallback and approved API/GPU letter names deployed with Reader revision `7e5c117`. |
| 3I.1–3I.11 | [Container packaging and private networking](../deploy/README.md) | Linux AMD64 review kit for v3H.26. [Verification and limitations](../deploy/VERIFICATION.md). |
| 3I.12A | Network-specific deployment kit and installation guide | Complete offline. Three Miniflux binding configurations passed synthetic Compose checks. |
| 3I.12B–C | Studio bridge and controlled connectivity | Windows bridge and task configured. VPS reached all three endpoints. Authenticated inference and reboot test pending. |
| 3I.12D.1–2 | Read-only runner assessment | Selected ubuntu-dev for a dedicated account and rootless Docker. |
| 3I.12D.3–4 | [Runner kit and offline verification](../deploy/runner/VERIFICATION.md) | Prepared for owner review. No live provisioning or registration. |
| 3I.12D.5 | Rootless Docker on ubuntu-dev | Engine and resource controls verified with synthetic workloads. IP access blocked. |
| 3I.12D.6 | [Runner staged on ubuntu-dev](../deploy/runner/ubuntu-dev/README.md) | 5.4.1 installed. Restricted HTTPS, guarded boot and disk checks verified. Unregistered. |
| 3I.12D.6A | Runner upgrade | 6.2.1 verified locally with Gitea 29.0.0 reachable. Registration pending. |
| 3I.12D.7 | Repository registration | Verified runner 1 on repository 26 only. Service inactive, zero tasks. |
| 3I.12D.8–8A | Runner activation and isolation | Synthetic run 1 passed in 25 seconds. Temporary branch removed. |
| 3I.12D.9 | [Reader CI](../deploy/ci/README.md) | Gitea verification run 7 passed in 40 seconds. Offline tests and local image build with non-root smoke check. |
| 3I.12D.10 | [Versioned Gitea publication](../deploy/ci/PUBLICATION.md) | Verified baseline 733cd66, digest checks and retention review. No deployment. |
| 3I.12D.11A–F | [Offline deployment agent](../deploy/agent/README.md) | Signed handoff, draining, status, incremental backups and rollback simulated. Owner review passed. |
| 3I.12D.11G | Isolated ubuntu-dev rehearsal | Passed five-minute observation, failed candidate rollback, quarantine and snapshot verification with synthetic data. |
| 3I.12D.11H–I | VPS assessment and preparation | Backup restore tested, protected directories staged and Miniflux attached to the Reader bridge without restarting. |
| 3I.12D.11J | Agent installation and trust setup | Installed inactive. Package manifest and signing key verified. No Reader container. |
| 3I.12D.11K | Initial private deployment | Signed run 10, verified Windows snapshot, restored data and checked private SSH access. Baseline paused. |
| 3I.12D.11L | Private update and rollback | One-time scheduled poll installed run 11. Controlled rollback restored run 10. Both five-minute observations passed. |
| 3I.12D.11M | Permanent activation | Signer, receiver and deployment timers activated during review and retained for production. |
| 3I.13A–C | Private administration and dual-stack www | Verified private access, tested isolated forwarding and migrated www with rollback protection. |
| 3I.13D | [Recovery and ingress](../deploy/VERIFICATION.md) | Verified backups, isolated restores, restricted Netmaker listener, public DNS and both eg-au paths. |
| 3I.13E | Public cutover | Complete. Verified Reader access, dev profile, translation, bilingual playback and private Miniflux boundaries. |
| 3I.14 | Phase 3I completion | Owner sign-off recorded. [Operations](../deploy/README.md) and [rollback](../deploy/ROLLBACK.md) documented. |
| 4: intelligence | Personal archive, deduplication, topic grouping, research and historical reasoning | On hold. The owner confirmed no existing AI Worker. |
| 5: learning | Vocabulary capture, optional Anki export/integration | Confirm card schema/audio provider and explicit user action; test only against dummy deck until authorized. |
| 6: personal radio | PWA, background listening, offline audio, personalised daily broadcast | Confirm privacy, storage and platform limits; opt-in scheduling/cost; no public feed without explicit approval. |

## Phase 1 test matrix
- Mock: authentication failures, network timeout, invalid JSON, empty category, missing content, non-ASCII/HTML, future dates, pagination, duplicate entries, upstream 429/5xx, read-only flag, stale star toggle, writes failing and upstream re-fetch.
- UI: dark desktop and mobile, keyboard/focus, scroll behavior, error/retry, unread/starred tabs, unsafe external link rejection.
- Security: unauthenticated request denied, configured URL not request-selectable, no upstream secret leakage even in debug/error, CSRF rejection, hostile RSS markup not executed.
- Build: backend dependency lock, tests/lint; frontend dependency lock, typecheck/tests/build; Docker build only locally if agreed. Document exact commands and actual results when code exists.

## Before any production deployment
Owner approves hostname, reverse proxy/TLS, service account, storage and backups, auth, deployment window and rollback. Verify no conflict with existing services, rotate exposed credential, then use a change plan; not part of this handover. Initial rollback is stopping/removing only the new service, preserving its data if desired. No changes to Miniflux schema or existing worker. Any approved upstream writes will persist unless explicitly reverted.
