# Roadmap and stage gates

Phase 1A is implemented locally. See the [achievements and verification checklist](../README.md#verification-checklist). Owner acceptance is pending. Earlier owner API checks predate this implementation. Dates, resource budgets and provider choices are not committed.

| Stage | Deliverable | Gate before starting / exiting |
|---|---|---|
| 0: handover | This ZIP, sanitized evidence, kickoff instructions | Delivered once verified; owner creates private repo and selects Phase 1 stack. |
| 1A: read-only vertical slice | Authenticated server proxy, dynamic categories, paginated entries, safe text extraction, responsive dark UI, test fixtures | Stack and local authentication approved. Offline tests and build passed. Awaiting [manual acceptance](LOCAL.md#manual-acceptance). |
| 1B: status controls | Read/unread and star/unstar with concurrency/error handling; mock integration first | Verify installed Miniflux version and endpoint semantics. Owner explicitly approves exact live test entry and restoration plan before real mutation. |
| 2: English audio | Provider abstraction, cached MP3, player and continuous queue | Confirm provider, budget, terms/data flow, secret handling; mocked tests; optional limited paid sample. |
| 3: bilingual | Translation cache, language toggles, paired title/excerpt and independent voices | Confirm translation provider, target language and sequencing; review cache economics and failure behavior. |
| 4: intelligence | Read-only adapter to existing AI Worker output, relevance filters and summary view | Confirm whether worker is still active, API/export contract and data ownership; no worker changes without separate approval. |
| 5: learning | Vocabulary capture, optional Anki export/integration | Confirm card schema/audio provider and explicit user action; test only against dummy deck until authorized. |
| 6: personal radio | PWA, background listening, offline audio, personalised daily broadcast | Confirm privacy, storage and platform limits; opt-in scheduling/cost; no public feed without explicit approval. |

## Phase 1 test matrix
- Mock: authentication failures, network timeout, invalid JSON, empty category, missing content, non-ASCII/HTML, future dates, pagination, duplicate entries, upstream 429/5xx, read-only flag, stale star toggle, writes failing and upstream re-fetch.
- UI: dark desktop and mobile, keyboard/focus, scroll behavior, error/retry, unread/starred tabs, unsafe external link rejection.
- Security: unauthenticated request denied, configured URL not request-selectable, no upstream secret leakage even in debug/error, CSRF rejection, hostile RSS markup not executed.
- Build: backend dependency lock, tests/lint; frontend dependency lock, typecheck/tests/build; Docker build only locally if agreed. Document exact commands and actual results when code exists.

## Before any production deployment
Owner approves hostname, reverse proxy/TLS, service account, storage and backups, auth, deployment window and rollback. Verify no conflict with existing services, rotate exposed credential, then use a change plan; not part of this handover. Initial rollback is stopping/removing only the new service, preserving its data if desired. No changes to Miniflux schema or existing worker. Any approved upstream writes will persist unless explicitly reverted.
