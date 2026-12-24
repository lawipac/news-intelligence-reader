# Requirements

## Status language
**Confirmed** = owner explicitly intends this or demonstrated it in the conversation; **Observed** = historical evidence, not necessarily a current configuration; **Proposed** = previously recommended scope/behavior, requires owner confirmation; **Deferred** = not part of initial implementation. P0/P1 mean priorities within the corresponding phase, not approval to build all phases now.

## Product goals and constraints
| ID | Status | Requirement |
|---|---|---|
| G1 | Confirmed | Independent custom Miniflux reading client using the REST API. |
| G2 | Confirmed | Enable read-aloud news; original motivation is English and Chinese content from the TwinRead Pro view. |
| G3 | Confirmed | Preserve existing Miniflux and AI Worker; no production changes during handover. |
| G4 | Observed | Owner uses Windows/Firefox, TwinRead Pro; initial Firefox voice test gave an empty voice list. |
| G5 | Observed | Existing reader uses dark editorial UI with prominent title, smaller excerpt, muted action icons and source/time badges. |
| G6 | Proposed | Private same-origin responsive web app, desktop first, mobile-friendly. |
| G7 | Proposed | Server-side translation and MP3 generation with cache; avoid browser voice dependency. |
| G8 | Proposed | English, Mandarin and alternating bilingual listening; configurable speed and continuous category queue. |

## Phase 1: core reader (proposed MVP)
| ID | Priority | Behavior | Acceptance criterion |
|---|---|---|---|
| R01 | P0 | Server-side connectivity using a configurable API base URL and key | Mock authentication success/failure; no upstream token in browser payload or bundle. |
| R02 | P0 | Dynamic categories, unread/all/starred filters, source labels | All seven observed categories load from fixtures; add a fixture category and it appears without code changes. |
| R03 | P0 | Paginated article list | Total received from upstream; page/load more; no duplicate IDs on append; loading/error/empty states. |
| R04 | P0 | Show headline, readable excerpt, source, local relative time and original link | Correct display for plain/HTML content, Unicode, missing dates, empty content; safe URL and no external HTML execution. |
| R05 | P0 | Article detail with full available RSS content | Clearly label feed content vs external article; opening details does not silently mark read unless owner opts in. |
| R06 | P0 | Explicit mark read/unread, star/unstar | Mock state changes with reliable errors/rollback; reflect upstream state after re-fetch; live mutation blocked until separately approved. |
| R07 | P0 | Safe private UI | Auth gates, CSRF on writes for session auth, fixed upstream, no raw response passthrough. |
| R08 | P0 | Dark responsive editorial UI and keyboard-operable controls | Desktop and narrow mobile views free of clipping; visible focus; contrast; actionable errors. |
| R09 | P1 | Read counts and search | Counts from supported endpoint or clearly labeled scoped totals; debounce search, retain filter on refresh. |
| R10 | P1 | Date/discovery ordering and future-date handling | Future-dated fixture clearly labeled; option to exclude it without marking read; dates normalized correctly in Sydney timezone. |

Miniflux remains authoritative; no feed CRUD, content rewriting, auto-mark-all-read, subscription management or direct DB access in MVP. Readonly mode must be default for real configurations.

## Phase 2: audio
- A01 (P0): English title and excerpt synthesis using confirmed provider; individual play, play all visible filter queue, pause/resume, stop, previous/next; progress, loading and error feedback.
- A02 (P0): Stable queue snapshots of entry IDs (not positions); active item highlighting; optional autoscroll; explicit stop at end. Never play an article twice because it moved in the list.
- A03 (P0): Voice selector, playback speed (proposed 0.75–2x), volume; actual supported voices fetched from configuration/provider, not assumed; browser media playback after user gesture.
- A04 (P0) Preserve usable audio by source, owner, article, language and mode. Record settings, input digest and provider identity as provenance. Changing voice, pronunciation or content does not replace existing recordings. Explicit regeneration must publish atomically. Apply [Option B storage and preparation limits](PREPARATION.md). No generation solely from opening the Reader.
- A05 (P1) Support English headline or headline with excerpt as a continuous recording. Preserve independent global synthesis and playback controls. Listening and regeneration never mark articles read or change stars. Full articles, sentence replay and automatic reading-state changes are outside Phase 2.
- A06 (P1) Roll ahead by 1–20 articles while playing. Manual or explicitly scheduled preparation can run independently and must never initiate playback. Surface failures and allow safe recovery.
- A07 (P0) Verify audio API capabilities before enabling controls. Offer authenticated diagnostics without article contents, credentials or internal paths.
- See [Phase 2F acceptance](AUDIO_ACCEPTANCE.md) for offline checks, performance criteria, listening review and the separate live approval gate.

## Phase 3: bilingual
- B01: Translate original title and preview text to simplified Chinese (Mandarin) using an approved provider; show original and translation distinctly; TwinRead Pro translations are not persisted by Miniflux.
- B02: Cache translated text by source text hash, source/target language, provider, model/options and version; never treat untranslated fallback as Chinese.
- B03: Support EN-only, 中文-only, EN→中文; proposed sequence English title, Chinese title, English excerpt, Chinese excerpt. Keep language mode explicit and per segment.
- B04: Independent language voice choices; handle missing translation with visible retry/skip, never play English disguised as Chinese.
- Acceptance: synthetic provider response, translation invalidation on changed content, language order and unavailable translation tests. No browser DOM scraping required.

## Deferred capabilities
Phase 4: optional integration with existing AI Worker summaries/relevance/category fields after contract review, never direct writes to its DB.
Phase 5: vocabulary extraction, example sentences, pronunciation and optional Anki integration (explicit add/confirm).
Phase 6: mobile PWA, background playback where supported, offline/cache downloads, personalized daily audio broadcast. No promise of background autoplay on every platform. Consider a separate podcast endpoint only after privacy/authorization review.

## Nonfunctional requirements (proposed)
- Single-owner private deployment first; no multi-tenant assumptions. Explicit auth, safe session lifecycle.
- Bounded page sizes (initial 30, max 100 suggested); bounded batch requests, timeouts and no continuous polling unless enabled.
- Never expose upstream profile custom JS/stylesheet, feed cookies/passwords, API keys, proxy URLs or integration URLs in frontend.
- Keep UTC internally, render in selected timezone (Sydney proposed); no server date assumption.
- Support Unicode, accessible navigation and safe logs. Test offline; deterministic fake clock/provider.
- Manual refresh and clear failure states; never show stale data as fresh. Cache deletion and disk usage controls later.
- Document dependencies, license choices, supported browsers, config, rollback and limitations.
