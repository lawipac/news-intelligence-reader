# Reader v3H.23 through v3H.25

All three releases were activated on loopback port 8080 for eligible Miniflux accounts. The owner approved completion. The [achievement checklist](../README.md) and [roadmap](ROADMAP.md) link to these results.

## v3H.23

- [x] Continuous Play All crossed the 500-item queue boundary. The synthetic Unread run completed 517 unique articles, 1,034 ordered English and Mandarin clip starts and 517 confirmed mock reads. All articles completed 64 items across three batches with 128 clip starts. Both tests used accelerated fixtures. The navigation check confirmed a finished queue clears on changing views and stays cleared after reload.
- [x] Fully heard rows leave the pane at page turns. Skipped and incomplete rows remain. The counter, saved queue and reversal operate per batch. See [listening behavior](LISTENING.md).
- [x] Verified 8,400 silent samples at 24 kHz between the Mandarin Kokoro title and excerpt using synthetic audio. This gives 350 ms at normal speed. Cached audio keeps its original timing until regenerated.
- [x] Added the account-specific Failed translations list. Verified pagination, retry, source changes, isolation, persistence and preservation of usable translations. Older browser-only failures cannot be reconstructed. See [translation review](TRANSLATION_REVIEW.md).

## v3H.24

- [x] Activated the glass audio bar. The background defaults to 25% opacity. Labels and controls remain opaque. The Playback slider previews 0–100%, closing cancels changes and the highlighted Save preferences button persists the setting per account.
- [x] Verified the live login screen and served build. Edge exercised preview, cancellation, save and reload using the deployed frontend and synthetic account operations.

## v3H.25

- [x] Activated numbered saved searches with the slash shortcut, automatic focus, Enter to submit and Escape to close. Verified truncation, full tooltips, numbering, zero results, removal, Undo and persistence in Edge using synthetic accounts. See [search limits and behavior](MANAGEMENT_REVIEW.md#saved-history-searches).
- [x] Verified the live login and asset bytes. Unauthenticated search returned HTTP 401. The accounts build, type checking, ESLint, Ruff, 233 backend tests and 14 frontend unit tests passed at release close. The backend suite emitted a Starlette TestClient deprecation warning.
- [x] Compared the Reader account search adapter with direct Miniflux 2.3.5 results using the existing dev credential (ID 3). Two read-only passes issued 39 GET requests in total. No saved searches were added to the live account.

| Query | Matches | Read | Unread | Starred |
| --- | ---: | ---: | ---: | ---: |
| says | 21 | 5 | 16 | 1 |
| china | 12 | 3 | 9 | 1 |
| China says | 1 | 0 | 1 | 0 |
| technology | 0 | 0 | 0 | 0 |
| Synthetic no-match control | 0 | 0 | 0 | 0 |

The default 30-row requests matched the reference order. Five-row pagination returned five pages for “says” and three for “china”. Both sets matched exactly, without duplicate or missing IDs. In each query two positions exchanged order among articles sharing a publication timestamp. Counts reflect the audit snapshot. Before and after each pass all 129 IDs matched, including 19 read, 110 unread and 10 starred. No read or star flags changed. Normal Miniflux authentication metadata and server logs may update on reads.

## Studio fixes

- [x] English Voice Studio on 8880 now prepares named regnal ordinals. The selected English suite passed 35 checks, including British phonemes. The requested Alice UK clip was regenerated and heard as “Pope John Paul the Second”. The new 11.95-second WAV matched its synthesis identity. The previous 452 WAV checksums and 307 existing translation rows matched the pre-repair backup. Only one WAV was added during that repair.
- [x] Translation Studio on 8881 recognizes regnal suffixes, thousand and million counts in supported contexts, upper bounds, abbreviated calendar dates, investigation counts and decade equivalents. The final offline suite passed 122 tests. Incorrect scales, missing upper limits, reversed dates and wrong decades were covered.
- [x] Five failed translations were recovered locally. Reviewed equivalent wording preserved the original source fingerprints for the regnal title, 30K count and 1M limit. The deadline remained inclusive of 2033 and waiting for treatment was expressed as timing. The two later calendar retries preserved January 6 and the 1970s. Both cleared the failure list. No bulk regeneration was performed.

These services live outside the Reader repository. The patch files capture their changes without databases, credentials, article dumps or recordings. For an installation at the preceding versions, check each patch with `git apply --check` in the corresponding Studio directory before applying it. Skip patches already installed. The English patch is [regnal ordinals](kokoro-regnal-ordinals.patch). Apply the Translation Studio patches in order.

1. [Regnal titles and thousands](translation-studio-title-counts.patch)
2. [Millions and upper bounds](translation-studio-title-counts-million.patch)
3. [Calendar and investigation counts](translation-studio-calendar.patch)
4. [Magnificent 7 stock-group names](translation-studio-stock-group.patch) · [Follow-up verification](TRANSLATION_REVIEW.md#magnificent-7)

## Preservation and rollback

Each restart followed a private backup and comparison. The activation snapshots below include normal account activity between releases. The earlier Studio repair figures refer to a separate point in time.

| Reader | Accounts | WAV files | Translation versions | Backup discrepancies |
| --- | ---: | ---: | ---: | ---: |
| v3H.23 | 3 | 392 | 247 | 0 |
| v3H.24 | 3 | 392 | 282 | 0 |
| v3H.25 | 3 | 454 | 309 | 0 |

Account settings, credentials, valid sessions, activity, listening state and schedules were checked. The failure index is an additive SQLite table. Search history and tint use existing account preferences. Follow the [accounts build instructions](MANAGEMENT_REVIEW.md#rebuild-and-restart). To roll back these three Reader releases, back up current private data, stop the Reader and run commit `8f0a234` with its matching accounts bundle in `.tools/dist322accounts`. Retain current data. Studio rollbacks are independent and use the reverse patch order.
