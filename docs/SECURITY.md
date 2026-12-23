# Security and operational safeguards

## Existing credential exposure
The owner's API output showed a Miniflux token embedded in existing browser-side custom JavaScript (excerpt loader). Treat that token as exposed; this package deliberately excludes the value, custom JS, raw dumps, feed credentials and profile internals. Never reuse it. Revocation and migration of that loader are separate operational changes: coordinate with owner first, remove browser-embedded credentials, revoke affected token, verify former token is rejected where authorized, and issue a new dedicated token for the backend. Do not silently break existing UI or rotate any credentials during handover.

## Trust boundaries
- Browser: authenticated app session, safe DTOs only. No Miniflux/Azure keys in frontend environment variables, HTML, JS bundles, localStorage, source maps or URLs. Do not forward raw upstream response, headers or exceptions.
- Reader backend: holds credentials via private environment/secret file with restricted permissions. Use same-origin API, HTTPS in production, secure/HttpOnly/SameSite cookies (if session-based), CSRF token or equivalent robust protection for state-changing actions. Require authentication for all article/cache/audio endpoints; no anonymous accessible proxy. If trusted SSO proxy used, strictly restrict listener and trusted identity headers; no bypass from clients.
- Miniflux: fixed configured URL (owner controlled, no arbitrary URL from requests); verify TLS; bounded upstream redirects or block cross-origin redirects so token cannot follow to third party. Dedicated token may inherit owner's permissions; do not assume scopes or claim read-only token support. Enforce application read-only mode and explicit endpoint allow-list.
- Providers: no article text sent to Azure or other external service until approved; send only required content, not metadata/secrets. Consider publisher terms, paywalls and data processing obligations. Cost control via cache, configured daily characters/job quota, rate/concurrency and text-length limits; deny when exceeded.
- RSS content untrusted: parse as data, render text via normal Vue escaping, no v-html for raw content, avoid script/event/style/iframe execution. Validate link protocol (http/https only), rel=noopener noreferrer for new tab, no automatic crawling/tracking pixels. Restrict CSP and provide safe headers.
- Audio and local DB: private data volume, authenticated access, generated opaque filenames; prevent path traversal, symlink escape, guessing/cross-owner reuse. No public static /data mount. Cap disk growth and document retention/backup/encryption considerations.

## Secret hygiene
- Keep .env.example placeholder-only. Real .env and secret files ignored, never upload to Codex chat or commit. Use secure local configuration; validate missing values without printing values. Avoid command tracing, HTTP debug logs and full API dumps.
- Structured logging: endpoint name/status, latency, cache metrics, request correlation ID, no content, auth header, query secrets, user profile JS, feed passwords or cookies. Redact exception details returned to clients. Test with fake credential canaries.
- Before committing or exporting, inspect staged files including ignored-file mistakes, run secret detection, review generated artifacts. A .gitignore does not protect secrets already tracked; if found, revoke/rotate, coordinate history cleanup and access review, never just delete latest line.
- Do not use production admin credentials for automated tests. Mock API and cloud provider. Private repository is not a secret store.

## Deployment and access
- Local binding 127.0.0.1 by default, readonly enabled, external providers disabled. Production topology, hostname and auth are approval-dependent.
- Non-root container, minimal permissions/image, private volume, dependency updates reviewed, pinned versions/lockfiles. No privilege escalation, docker.sock mounts, host DB volumes or host networking by default.
- Keep existing Miniflux/DB/AI Worker networks and deployment files unmodified; access via documented REST only. No restart, DNS/cert/proxy/firewall changes, migrations or production SSH without approval. Verify configuration and backup/rollback plan for the *new* service only.
- Log upstream failures without revealing secret details. Enforce timeouts, bounded pagination and rate limits. Do not attempt upstream auth retries with guessed tokens. No unbounded job queues.
- Manual write smoke tests need separate explicit approval and known entry; restore initial state. Never run destructive endpoints.

## Release checklist
[ ] Owner confirms auth, hostname/transport and read-only defaults.
[ ] Dedicated new key stored securely; exposed key rotation coordinated and verified separately.
[ ] No raw upstream fields, source logs or credentials in repo; secret scan passes.
[ ] Auth, CSRF, hostile content, URL validation, missing-key, rate-limit, timeout and write-disabled tests pass.
[ ] Only same-origin app API exposed; no direct public cache/database; session/log redaction checked.
[ ] Provider opt-in and budget/cap tested before paid usage.
[ ] New service storage and rollback documented; existing services unaffected.
