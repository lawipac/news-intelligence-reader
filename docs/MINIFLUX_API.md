# Miniflux integration — sanitized API evidence and contract

## Provenance and status
Owner's pasted terminal transcript from December 2026 (file name: Pasted text(20261220-141953).txt), plus conversation around the API tests. Owner reported all tests passed. The original file is **not included** because it contains sensitive configuration and a credential. No live calls were made by the handover author. The installed Miniflux version is not yet established.

Base URL: `https://news.lawipac.com`. Authentication header: `X-Auth-Token` (actual value omitted). Requests use TLS. Current official reference: https://miniflux.app/docs/api.html — follow its REST reference link; match the installed release tag rather than relying on development-branch behavior. Earlier versions may use older documentation.

## What was verified in the owner transcript
| Request | Result |
|---|---|
| GET /v1/me | JSON profile, authenticated owner account, dark sans serif, published_at descending, 100 entries/page, mark_read_on_view true, timezone Atlantic/Stanley; also sensitive custom JS and stylesheet (do not forward or copy). |
| GET /v1/categories | Seven categories below. |
| GET /v1/entries?status=unread&limit=10&order=published_at&direction=desc | JSON with total 1162, entries array. |
| GET /v1/categories/5/entries?status=unread&limit=10&order=published_at&direction=desc | Category-specific articles with nested feed/category metadata. Prior conversation summarized 490 unread Business entries at that snapshot; not a current count. |
| GET /v1/categories/5/entries?status=unread&limit=10 (jq projection) | Article metadata/content projection successful per owner's reported tests. |

Read operations tested only; write/bookmark synchronization NOT proven. No API response token retained.

| Category id | Title |
| ---: | --- |
| 4 | AI & Technology |
| 5 | Business |
| 2 | CyberSecurity |
| 9 | FactCheck |
| 6 | Fintech |
| 3 | Infrastructure |
| 8 | Sydney and Life |

Categories/counts are snapshot data, not constants. Dynamic list should come from upstream each session/refresh.

### Data observations
- Response includes total and entries. Each entry includes id, feed_id, title, content, url, language, published_at, created_at, changed_at, status, starred, tags, enclosures, nested feed/title/category. IDs are numeric and state is per authenticated Miniflux account.
- Financial Times entries commonly contain just a short plain-text excerpt. Other sources may include large HTML bodies, lists, tables, enclosures and entities. Do not claim the complete publisher article is available from RSS.
- Finextra has future-dated event entries: two showed publication dates in Jan/Feb 2027 while retrieved in Dec 2026. Mark/optionally filter future dates (or order by discovery if supported). Keep original timestamp semantics.
- Profile timezone Atlantic/Stanley produced offset -03:00 in sample entries; proposed separate client timezone Australia/Sydney. Do not change upstream settings automatically.
- Raw profile can include custom JS containing a key; raw nested feed may include cookie/password/proxy/integration fields. Never send raw response to browser.

## Synthetic, minimized upstream response fixture (illustrative, not a verbatim dump)
```json
{
  "total": 1,
  "entries": [
    {
      "id": 101,
      "feed_id": 8,
      "status": "unread",
      "starred": false,
      "title": "Example business headline",
      "content": "<p>Example RSS excerpt &amp; analysis.</p>",
      "url": "https://example.com/story/101",
      "language": "en",
      "published_at": "2026-12-20T09:00:01-03:00",
      "created_at": "2026-12-20T09:41:37-03:00",
      "changed_at": "2026-12-20T09:41:37-03:00",
      "reading_time": 1,
      "tags": ["Newspapers"],
      "enclosures": [],
      "feed": {
        "id": 8,
        "title": "Example news source",
        "category": {"id": 5, "title": "Business", "hide_globally": false}
      }
    }
  ]
}
```
A category response is an array of objects with id, title, user_id, hide_globally. Test missing/empty/HTML/entity-encoded content, future date, long excerpt and unknown optional fields. Use example.com links and placeholder values only. Add adversarial markup and secret-shaped synthetic fields to prove they are filtered.

## Candidate endpoints for implementation
| Method/path | Purpose | Evidence status |
|---|---|---|
| GET /v1/me | Check auth, project only safe fields | Owner tested |
| GET /v1/version | Installed version | Not tested |
| GET /v1/categories | Categories | Owner tested |
| GET /v1/entries | List, total, filters, pagination | Owner tested basic query |
| GET /v1/categories/{id}/entries | Scoped list | Owner tested |
| GET /v1/entries/{id} | Single entry detail | Candidate; existing excerpt-loader JS uses it, explicit direct test not shown |
| GET /v1/feeds | Feed metadata | Verify |
| GET /v1/feeds/{id}/entries | Feed-specific list | Verify |
| GET /v1/feeds/counters | Unread/read counters | Verify contract |
| PUT /v1/entries | Set entry status using entry_ids array and status | Verify installed version, no live tests yet |
| PUT /v1/entries/{id}/bookmark | Typically toggles starred state | Verify installed version, no live tests yet |

List filters proposed: status (unread/read), starred=true, limit/offset, order=published_at & direction=desc; omit status for all if confirmed. Search, discovery-time ordering, future date filters and count response shape must be verified against installed release. Do not assume raw HTML can be used safely. Exclude destructive/admin endpoints, feed refresh or feed CRUD from MVP.

## Safe manual read-only smoke tests
Only after owner approval, in own terminal (UCRT64/Git Bash/Linux Bash) with new dedicated key and jq. Do not run as part of automated tests. Keep xtrace off; do not share raw output. Token in curl invocation may be visible to local process inspection, so use a trusted workstation; production client reads secret securely from runtime configuration.

```bash
set +x
MINIFLUX_URL=https://news.lawipac.com
read -rsp 'Miniflux API key: ' MINIFLUX_TOKEN
echo
api() {
  curl --fail-with-body --silent --show-error --max-time 20 \
    -H "X-Auth-Token: $MINIFLUX_TOKEN" "$MINIFLUX_URL$1"
}
api '/v1/version'
api '/v1/me' | jq '{id,theme,language,timezone}'
api '/v1/categories' | jq 'map({id,title,hide_globally})'
api '/v1/entries?status=unread&limit=10&offset=0&order=published_at&direction=desc' \
  | jq '{total,entries:[.entries[]|{id,title,status,starred,language,published_at,created_at,source:.feed.title,category_id:.feed.category.id}]}'
api '/v1/categories/5/entries?status=unread&limit=10' \
  | jq '{total,entries:[.entries[]|{id,title,status,starred,source:.feed.title}]}'
unset MINIFLUX_TOKEN
unset -f api
```

Do not paste profile/custom JS or complete feed response into chat, logs or Git. Review any titles/URLs before sharing. Use curl without verbose/trace, avoid token on shell history. If upstream returns 401/403, stop and check configured credentials/authorization; do not lower TLS security. Handle non-2xx, empty 204 for mutation, 429 and timeout explicitly; don't rely on jq succeeding as evidence of HTTP success.

## Write verification plan (not authorized now)
1. Verify installed release contract and select one owner-approved test entry. Record original status and starred state via GET.
2. Use mock integration tests first. Typical status body to verify: `{"entry_ids":[101],"status":"read"}` for PUT /v1/entries (101 is a synthetic ID only; never target it live).
3. Bookmark endpoint convention is a toggle; obtain current state, compare with desired state, serialize per-entry toggles, re-read after mutation. On timeout re-fetch instead of retrying blindly. No credentials in logs.
4. If separately approved for live mutation, perform one change, re-read to confirm, restore original state and verify restoration even if another step fails. Avoid racing other clients; report any ambiguity rather than guessing.
5. Do not send write requests in handover, test fixtures or default readonly mode. Confirm with owner any uncertainty about version or test entry.

## Phase 1B.2A verification boundary

Run the [offline report](LOCAL.md#offline-api-preview) from the backend. Its synthetic contract checks version format, profile ID, category shape, All, Unread, Starred, scoped entries, pagination, detail, timestamps and counts. It reports the synthetic version and counter strategy. No raw response, identity, credential or article text is printed. Missing test data can cause skipped checks.

These results describe only the fixtures. For 1B.2B, match documentation to the installed release before relying on filters, feed counter shape, hidden categories, timestamps or detail behavior. Confirm detail reads have no side effects before issuing one. The existing manual live examples are outside the scope of the offline report. No live token or server was tested.
