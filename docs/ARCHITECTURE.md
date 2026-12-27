# Architecture and decision record

## Phase 3B translation architecture

The [Reader translation service](TRANSLATION_REVIEW.md) uses local Qwen3-8B with manual Tencent regeneration. This supersedes the original Azure proposal. The sibling Translation Studio owns model inference and validation. The Reader owns account-scoped versions, active selection and audio coordination. No translation data is written to Miniflux.

## English audio architecture

[Local Kokoro narration](AUDIO.md) supersedes the earlier Azure and MP3 proposals for English audio. The authenticated backend resolves the article and streams private 24 kHz mono PCM16 WAVs. A session must verify dev ID 3 before any live audio access. Synthetic samples use a separate namespace. The model and pronunciation dictionary stay in the standalone service. [Phase 2D](LISTENING.md) adds a single browser media element, separate playback, queue and generation composables, authenticated snapshot and session routes and a seven-day recovery record in each audio database.


### Audio compatibility and recovery

An audio-enabled sample session or verified dev connection advertises API version 2 and four capabilities for audio, preparation, batch regeneration and diagnostics. The browser disables unsupported audio controls and explains how to restart and refresh. Article reading remains available. The server still enforces authorization on each route. GET /api/audio/diagnostics returns a bounded snapshot of local counts, storage, saved narrator and timing summaries. Opening settings also checks Studio health. No background health polling or automatic restart is introduced.

A single Reader process owns each audio directory. [Phase 2E preparation](PREPARATION.md) uses the same guarded audio service as direct playback. On restart it reconciles work against valid published files. A completely published batch is finished even if shutdown interrupted the final state update. Unfinished batches require explicit intervention.

### Bilingual acceptance architecture

See [Phase 3F](BILINGUAL_ACCEPTANCE.md) for the current independent provider boundaries, the dedicated AI machine migration design, session isolation and failure recovery. The earlier Phase 2 notes below describe the initial English-only contracts.

### Phase 2 bilingual extension review

The existing English keys include a language prefix, mode and article ID inside an account-specific directory. Preserve those keys unchanged. A future language needs its own namespace, voice preferences, provider identity and versioned translation metadata. The current queue uses unique article IDs. For paired narration, keep one row per article and represent language order and resume position within that row. Before adding another language, extend job deduplication, per-language status, storage protection, cancellation and recovery tests. The current English-only settings and queue schema do not implement bilingual playback. No translator, schema migration or second voice provider was added in Phase 2F.

## Current landscape (observed/reported)
Miniflux already aggregates RSS and uses PostgreSQL. The owner previously developed a separate AI Worker using English/Chinese summaries and relevance scores with a scheduled task. Its availability and interface today are unverified. No access to its code or database is required for Phase 1.

## Proposed deployment topology

```text
  Browser / future PWA
       | HTTPS, authenticated same-origin app API
       v
  Existing Caddy / Traefik (only after approval)
       |
  New Reader service (proposed FastAPI + compiled Vue)
       |----- Miniflux REST /v1 (existing service, authoritative)
       |       └── Existing Miniflux PostgreSQL (unchanged)
       |----- Local cache (optional SQLite + filesystem)
       |----- Translation provider (Phase 3, opt-in)
       |----- Speech synthesis provider (Phase 2, opt-in)
       └----- AI Worker adapter (Phase 4, contract TBD)
```

Frontend never calls Miniflux or Azure directly. Backend translates upstream JSON into a minimal app DTO; serves static frontend, same-origin app APIs and authenticated audio. No direct Miniflux DB access or changes to current Miniflux, PostgreSQL, subscriptions, user configuration or AI Worker.

### Proposed stack
- Python FastAPI, HTTP client with timeout and explicit schema validation; HTML parsing library for safe text extraction. Prefer provider adapters and typed DTOs.
- Vue 3 + TypeScript and Tailwind; native HTML audio playback for MP3. Choose dependency versions at implementation time, supported by lockfiles; document license requirements.
- Single service container with compiled frontend, non-root process and persistent data directory; Docker Compose later in Phase 1 if owner approves. No host networking needed by default.
- SQLite initially for local preferences, translations/audio metadata (start without DB if Phase 1 needs no persistence), local disk cache; don't add another PostgreSQL server merely for the MVP.
- Same VPS as Miniflux, optional `reader.lawipac.com`, suggested `/opt/news-reader`: all pending. Local development independent of this.
- Azure Neural TTS / Azure Translator proposed because owner already uses Azure TTS for Anki. Local Kokoro or Piper TTS and self-hosted translation remain alternatives; evaluate quality, Chinese support, deployment and licensing before adoption.

## Suggested internal API design — not implemented
All paths below are our own proposed app API, not Miniflux endpoints.

| Method/path | Purpose |
|---|---|
| GET /api/health | Minimal liveness; no secrets/dependency details exposed publicly |
| GET /api/categories | Safe category list, optional counts |
| GET /api/entries | Validated category/filter/sort/search/page parameters; upstream projection |
| GET /api/entries/{id} | Safe article detail |
| PUT /api/entries/{id}/status | Explicit desired read/unread state; only when write-enabled |
| PUT /api/entries/{id}/star | Explicit desired boolean, confirmed by upstream read-back; only when write-enabled |
| POST /api/entries/{id}/translation | On-demand approved provider/cache (Phase 3) |
| POST /api/entries/{id}/audio | On-demand generation/cache, language/segment/voice selected from allow-list (Phase 2+) |
| GET /api/audio/{opaque_id} | Authenticated cached audio response, range requests if needed (Phase 2+) |

Authentication/session endpoints depend on selected auth mechanism. Never proxy arbitrary upstream paths or pass arbitrary user-supplied text/URLs into paid providers. Enforce limits on enumeration and generation. Avoid expensive work on list requests.

### App DTOs (proposed)
Category: id, title, optional unreadCount. Entry: id, feedId, categoryId, sourceTitle, title, excerpt, optional detail text, originalUrl, language, publishedAt, createdAt, status, starred, safe tags. EntryPage: total, offset/limit, items, optionally next page indicator. Encode time as ISO-8601 UTC. No feed credentials, configuration, custom JS or raw profile.

Miniflux content may be plain text, entity-encoded text or lengthy HTML. Parse safely, remove scripts/styles/non-content, normalize whitespace/entities, use safe text rendering. Do not use regex stripping as the sole security boundary. For detail, plain text is sufficient in MVP; if rich HTML later, use robust allow-list sanitization and prohibit external resource loads by default.

### Synchronization and paging
Miniflux authoritative, read on demand. UI stores view state (filter/search/page/queue) locally; no full RSS replication. Offset paging can shift while new articles arrive: deduplicate IDs, avoid unbounded auto-fetch and reset on refresh. Validate installed filters and sort parameters first. One request per page; avoid per-entry upstream N+1 calls when list already includes content. A stale response cannot override a newer selection.
Use bounded retry/backoff for transient read-only failures; honor Retry-After when available. Re-fetch status/star on ambiguous mutation outcomes; never blindly retry toggle. Read/star writes disabled by default on live environments. Prefer desired-state write semantics in our API even if upstream uses a toggle.

## Phase 2/3 cache model (proposed)
Translation row: owner/instance namespace, entry ID (reference only), source hash, source language, target language, provider/model/options/version, translated text, created timestamp, last access. Audio row: namespace, entry reference, hash of exact text sent, voice, language, provider/engine/version, synthesis options, output format, file ID/path, duration, bytes, status/timestamps. Never use article title as filesystem path.
- Unique deterministic keys include all semantic synthesis/translation inputs; playback speed if implemented as browser playbackRate is not a synthesis key. Changed text/options create a new key. Namespace by deployment/user to avoid cross-user disclosure.
- Cache hit first; single-flight generation, limited concurrency and text size. Atomically write temporary output then rename; never cache partial or failed results as complete. Locks must also cover quota checks if multiple workers exist.
- Phase 2 choose synchronous bounded generation or an asynchronous job/status contract after measuring provider latency; no background service solely for initial reader.
- Configurable size/TTL/eviction, budget limits and manual clear-cache. Do not delete playing files without safe coordination. Log counts, latency and cache hits, not contents/credentials. Use SQLite migrations, backup and restore only for new reader's data.
- Audio queue is independent from unread list. Only successful completion of every selected segment may optionally mark read, never a failure/skip/stop.

## Decision register
| Decision | Status | Default/reason | Revisit when |
|---|---|---|---|
| Independent reader via REST | Confirmed | Owner chose customized independent client | Scope changes |
| Existing services untouched | Confirmed | Explicit user requirement | Explicit separately approved change |
| No implementation in handover | Confirmed | Explicit user requirement | New Codex implementation task |
| Vue/FastAPI/Tailwind | Proposed | Typed responsive UI, straightforward API layer | Before scaffolding |
| Auth | Open | Private single-owner session or existing trusted SSO; choose before implementation | Before exposing anything |
| SQLite/local cache | Proposed | Lightweight; no new DB server | Phase 2 concurrency/storage needs |
| Azure Speech / Translator | Proposed | Existing Azure familiarity; cloud usage opt-in | Before paid tests |
| Docker Compose/host/domain | Proposed | Fits current self-hosting | Before production plan |
| Timezone | Proposed | Sydney; upstream profile observed Atlantic/Stanley | Settings design |
| Queue/read behavior | Proposed | EN→Chinese; auto-mark off | Phase 2/3 user review |
| AI Worker interface | Open/deferred | No assumed API or schema access | Phase 4 |
| Budget/retention/SSO/mobile | Open | No automatic cloud spend; no unsupported claims | Relevant phase |

## Potential later repository layout
backend/ (app, adapters, tests); frontend/ (src, tests); tests/fixtures/ (synthetic only); docs/; Dockerfile; compose.yaml; runtime data/ (ignored). Do not create empty implementation boilerplate in the handover.

## Phase 1A approval

The owner approved FastAPI, Vue 3, TypeScript and Tailwind, a local single-owner Argon2id password and eight-hour in-memory sessions, same-origin loopback access, mock-only reads, Sydney display time, 30-entry pages and 350-character excerpts. No database, writes or deployment. The earlier proposal and decision table describe the handover. See [local operation](LOCAL.md) for implemented defaults.


## Phase 1B.1 implementation

The single-process synthetic adapter holds status and star overrides in memory. Every session sees the same sample state. GET /api/counts returns global and per-category unread totals plus their starred subsets. The UI uses matching loaded entries for its next offset, keeping nonmatching rows until refresh. Another tab can change results between pages. Refresh to reconcile external changes.

Authenticated PUT /api/entries/{id}/status accepts a read or unread status. PUT /api/entries/{id}/star accepts a strict starred boolean. Both require an exact local origin, X-Reader header and explicitly enabled sample editing. The service locks one ID, compares current state, makes at most one change and verifies by reading again. A no-op adds no history. The mock models bookmark toggling only. These routes establish no contract with an installed Miniflux release.

SQLite records operation ID, mock instance, owner namespace, entry ID, action and UTC time. It stores no article bodies. A history failure after verification produces a warning and preserves the confirmed state. Reads batch the latest activity by ID and action. Sample history and current state have separate lifetimes.

Lock acquisition waits up to 2 seconds, each mock step up to 5 seconds, and the operation up to 15 seconds. SQLite contention waits up to 0.5 seconds. The browser blocks conflicting actions while saving, shows a spinner and a slow notice after 2 seconds, aborts at 20 seconds and has a 25-second watchdog. Expired results cannot overwrite a newer operation. An uncertain entry offers a read-only check at GET /api/entries/{id}/state. Reconnection and tab visibility changes also trigger checks for visible uncertain entries. Other articles remain usable. Pagination waits while a loaded entry has uncertain filter membership.

## Phase 1B.2A — offline read-only adapter

ReaderSource projects categories, pages and details into the same browser models. SampleReader supports the existing sample workflow. ReadOnlyMiniflux requires an injected HTTPX MockTransport and exposes a fixed GET allow-list. Startup rejects real mode, live writes and an editable preview. Preview reads never attach sample SQLite activity. Sample state recovery and PUT routes reject preview sessions.

The preview limits concurrency to four, responses to 8 MB and API reads to 15 seconds overall. HTTPX is configured for 5-second connect and 10-second I/O limits. Mock transport does not exercise actual DNS, TLS or socket timeouts. Eligible transient errors receive one retry. Authentication failures and redirects are never retried. A 429 or a 503 with Retry-After starts a shared cooldown.

The adapter caches categories and numeric feed mappings for five minutes, counts for 30 seconds and no article payloads. Manual refresh bypasses these caches. It checks complete feed coverage and the global unread total before aggregating. Missing or inconsistent feed counters fall back to at most 12 scoped category queries. Unknown counts are omitted visually and flagged. The selected category's unread starred total uses its own filtered query. These are candidate semantics until the installed release is checked.

The browser retains the existing pane on a failed same-scope refresh and clears it when switching scope. It aborts a list load after 20 seconds and releases the UI after 25 seconds even if abort stalls. Tab resume after five minutes suggests refreshing. There is no polling or fallback to another data source.

## Phase 1B.2B — offline engineering

The default web application remains synthetic. The API preview and gated development Reader prefer category total_unread fields. Both use globally_visible for global lists and global unread totals, including starred views. Explicit category scopes retain all their feeds. Category totals can exceed global visible unread totals. Feed aggregation, if needed, is checked against an unfiltered total.

The [standalone verifier](MINIFLUX_API.md#phase-1b2b-verification-plan) has its own transport, endpoint and query restrictions, deadlines and request budget. It cannot be selected through the web session or preview flags. It does not use the Reader database or load a general-purpose API token. The default mode is synthetic. Explicitly authorized live runs must match the fixed HTTPS origin, release commit and development profile. The subsequent [live verification](MINIFLUX_API.md#live-verification-results) passed all 20 checks. Controlled tests confirmed explicit status and star updates in both directions. The web reader has no live write path.

To roll back, stop the standalone process, clear its private runtime variables and use the prior Reader build and source together. No data migration is required.

## Phase 1B.3A write boundary

The Reader keeps the GET-only development adapter separate from the explicit writer. Local PUTs include the expected status and starred flag alongside one desired field. The writer checks release, account, session and article scope, then reads current state under a per-entry lock. A satisfied request is a no-op. Other stale snapshots require reconciliation. There is no atomic compare-and-set against external clients.

One PUT to the fixed entries endpoint carries one ID and one field. The writer never follows redirects or retries PUTs. It re-reads after a successful response or lost acknowledgement. A failed check restricts the affected article until a GET can reconcile it. The 15-second operation budget includes lock acquisition (up to two seconds), required identity checks, the change and read-back. Controlled verification also waits for history and counter checks. Browser requests time out at 20 seconds with a 25-second watchdog.

Confirmed changes append UTC events in the private data directory under miniflux/news.lawipac.com, numeric user ID and mode. Verification, interactive and sample histories remain separate. Missing timestamps are never derived from Miniflux modification times. The UI retains changed articles until filter reload and displays warnings if history or counters are unavailable. A missing confirmation cannot establish the time or origin of an external change.

Verification restricts one process to a single target and four ordered state transitions. The recovery journal records intent before dispatch. See [interrupted verification](LOCAL.md#write-gates-and-rollback). No live verification was performed in this stage.

## Interactive performance

The FastAPI process shares one lazy HTTPX client per source across reads and writes. Four slots bound concurrency. Idle connections expire after 30 seconds. Redirects and environment proxies stay disabled and request cookies are stripped. Shutdown drains pending local history tasks and closes the client.

The local connection check after sign-in and manual refresh verifies the build and dev account. Interactive actions reuse successful verification for up to 60 seconds, then recheck on demand. This introduces a short identity-change detection window. Upstream authentication failures invalidate sessions and caches. Verification mode still checks identity on each operation.

The warm interactive path reads the article, sends one explicit PUT and reads it again. Only a confirmed change unlocks as successful. The server timestamps the event and queues its SQLite insert in order per article. The browser checks save status separately through a local authenticated endpoint. An abrupt shutdown can lose a pending local event. A storage or counter failure never replays a write.

After 500 ms without another action the browser requests authoritative counters. On a warm cache, a star change on an unread article refreshes starred unread totals only. A star change on a read article needs no new count query. A read change refreshes global and category unread counts and also starred unread if relevant. Stale or cold caches and manual refreshes can require a full fetch. Generation checks prevent older responses from replacing newer state. View changes, logout and unmount cancel outstanding browser count work. Counts can briefly lag the article.
