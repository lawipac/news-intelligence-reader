# Local reader setup

Use PowerShell at the repository root. Tested with Node 24, npm, Python 3.12 and uv on Windows. Dependency installation needs package registry access. The default runtime and automated tests use synthetic data only. No Miniflux or provider configuration is needed.

```powershell
# If using the workspace-local tools installed for this checkout
if (Test-Path .tools/uv.exe) {
  $env:Path = "$(Resolve-Path .tools);$env:Path"
  $env:UV_PYTHON_INSTALL_DIR = (Resolve-Path .tools/python).Path
}
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ../backend
uv sync --frozen --python 3.12
# Only for first setup or an intentional password change
uv run python password.py
$env:READER_ENABLE_LIVE_READS = "false"
$env:READER_MOCK_MODE = "true"
# Optional interactive sample mode in this PowerShell session
$env:READER_READ_ONLY_PREVIEW = "false"
$env:READER_READ_ONLY = "false"
uv run uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Open http://127.0.0.1:8080 in Firefox. Use a unique local password (12–512 characters). The setup command creates or updates READER_PASSWORD_HASH in the ignored root .env. Keep this file private. Repeat the password command with the server stopped to change the password. No default account password is provided.

Run one process on a trusted local machine. Sessions expire after eight hours or on restart. The local HTTP cookie is HttpOnly and SameSite Strict. Use only loopback, since other services sharing the host can receive cookies. HTTPS with Secure cookies and separate approval are prerequisites for deployment. Stop with Ctrl+C to roll back. No migration or upstream change is involved.

For frontend development, optionally run npm.cmd run dev from frontend in a second terminal with the backend running. Use http://127.0.0.1:5173. Rebuild for the compiled view.

## Development Reader gate

Phase 1B.2C passed the approved dev browser check. Further live verification requires separate approval. A real GET can update login and key usage timestamps and create normal server logs.

### Configuration after approval

Use a single local process and the existing independent Reader password. Set the following values privately in the backend environment. Supply MINIFLUX_API_TOKEN separately using a dedicated dev API key. Check its ownership before enabling reads. The web process never falls back to READER_VERIFY_API_TOKEN and needs no Miniflux password. Leave credentials out of command lines and screenshots.

```dotenv
READER_MOCK_MODE=false
READER_READ_ONLY_PREVIEW=false
READER_READ_ONLY=true
READER_ALLOW_LIVE_WRITES=false
READER_ENABLE_LIVE_READS=true
MINIFLUX_URL=https://news.lawipac.com
MINIFLUX_EXPECTED_USERNAME=dev
```

PowerShell environment variables override the root .env file. Open a fresh shell if previous sample mode flags are still set. Keep .env contents out of troubleshooting reports.

Use the loopback server command above without the interactive sample overrides. Startup and local login make no upstream requests themselves. After sign-in the browser calls the local connection endpoint, which checks version 2.3.5, the expected build and the dev identity before enabling data routes. Manual refresh repeats these checks. The process pins the numeric account ID. A mismatch or upstream authentication rejection invalidates local sessions and clears cached counts and categories. No sample fallback, account selector, live SQLite activity or write operations are available.

Categories cache for five minutes and unread counts for 30 seconds. Refresh bypasses both caches. Global lists and totals use visible subscriptions. A selected category includes its own hidden subscriptions. There is no polling. Four concurrent GETs share a cooldown. Connect and read timeouts are 5 and 10 seconds, with one eligible retry, a 15-second backend operation deadline, 20-second browser timeout and 25-second recovery timer for list and article loads.

### Repeatable manual checks for future approved runs

- [ ] Sign in locally and confirm Live · Read only, dev, release, refresh time, latency and count strategy in connection information.
- [ ] Compare global and category lists, unread superscripts, browser title and starred counts against the dev account. Check empty views and pagination.
- [ ] Open a headline. Compare Sydney publication and retrieval times. Confirm plain text structure, no automatic publisher requests and no invented activity dates.
- [ ] Use N and P within loaded articles, then Escape. Confirm list focus, scroll position and unchanged read and star state. M and S must have no effect.
- [ ] Refresh mid-list. Confirm position recovery or the return option when the article is outside the refreshed window. Check sign-out clears protected content.

To roll back, stop the local process, remove the runtime credential, restore mock mode and read-only mode, disable live reads and preview, and restart. No database migration is required. Personal-account access and live write tests require separate decisions.

## Offline API preview

The API preview and default compatibility report use HTTPX MockTransport with synthetic credentials and reserved .invalid hosts. The Phase 1B.2B report emulates Miniflux 2.3.5 and includes hidden subscriptions for visibility checks. The web preview retains its original 49 sample entries. The standalone CLI never loads the Reader configuration. See the [verification plan and evidence limits](MINIFLUX_API.md#phase-1b2b-verification-plan).

From the project root, with the backend environment, local password and frontend build already set up, stop the previous local Reader and run these commands in PowerShell.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.compatibility
$env:READER_MOCK_MODE = "true"
$env:READER_ALLOW_LIVE_WRITES = "false"
$env:READER_READ_ONLY = "true"
$env:READER_READ_ONLY_PREVIEW = "true"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Open http://127.0.0.1:8080 and sign in. To return to the previous sample reader, stop with Ctrl+C, set `$env:READER_READ_ONLY_PREVIEW = "false"` and restart. There is no migration. Interactive sample history remains separate and untouched.

### Preview acceptance

Use this checklist for repeat manual tests. The [Phase 1B.2A completion checklist](../README.md#phase-1b2a-completion-checklist) records verified results.

- [ ] Confirm the header shows “Mock API · Read only”. Open it to check the source, connection, last refresh and elapsed time. No live version is claimed.
- [ ] Verify 40 unread articles and 10 unread stars. Select Business and check 6 unread and 1 unread star. Check All, Starred and pagination.
- [ ] Open a headline. Confirm metadata shows synthetic publication and retrieval times, with unknown action dates unavailable. Read and star icons describe state. M and S do nothing.
- [ ] With browser networking temporarily offline, refresh the current view. Confirm articles remain visible with a warning. Switch category and confirm the previous list disappears. Restore connectivity and retry.
- [ ] Repeat at narrow width and verify the dialog and controls remain accessible. Sign out when done.

## Sample mode and rollback

For an existing installation with the built frontend and password, stop any previous local Reader with Ctrl+C in its terminal. From the project root run the following in PowerShell.

```powershell
Set-Location backend
$env:READER_READ_ONLY_PREVIEW = "false"
$env:READER_READ_ONLY = "false"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Expect “Sample data” in the header. To disable edits, stop the process, set `$env:READER_READ_ONLY = "true"` and restart. Keep READER_ENABLE_LIVE_READS false for all sample modes. Leave READER_MOCK_MODE true and READER_ALLOW_LIVE_WRITES false. Invalid live settings prevent startup.

The 49 synthetic articles reset to their initial status on restart. Each run generates fresh sample dates. The latest verified actions for each sample ID remain visible across runs, so they can predate the current sample retrieval. Initial unread time uses sample retrieval. A starting read or starred flag carries no invented action time.

The first confirmed change creates the activity table in ignored `data/reader.sqlite3`. READER_DATA_DIR is relative to the repository root unless absolute. Keep this directory private and outside the frontend. With the process stopped, copy the database to a private backup for restore or select a fresh directory to start a separate history. No migration of Miniflux data is involved. Phase 1A ignores this database.

## Checks

From backend with the environment above, run the following. Browser installation is a one-time download. The browser suite starts isolated loopback processes on 8081 (sample edits) and 8082 (read-only API preview) using synthetic logins.

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
Set-Location ../frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test:unit
npm.cmd run build
npx.cmd playwright install firefox
npm.cmd run test:e2e
```

## Manual acceptance

This is a reusable checklist for a fresh run. See the [completed milestone](../README.md#phase-1b1-completion-checklist) for recorded verification. Start in interactive sample mode with a fresh process.

- [ ] Open the keyboard icon beside Keyboard shortcuts. Verify all seven keys appear. Close with Escape and check that focus returns to the icon. Repeat with shortcuts disabled.
- [ ] Open a headline and check Published and Last read. Star the article and check that Starred appears with its Sydney timestamp. Unstar it and verify the field disappears.

- [ ] Verify the tab shows 40 unread with 30 loaded. Mark one read. The count falls to 39, the article stays in place and its background changes. Load more and confirm 40 rows including the retained one. Reverse the action before refresh.
- [ ] In Business, confirm 6 unread. Change an article in its detail dialog and check the list, category superscript and title agree. Refresh and verify the read article leaves Unread.
- [ ] Unstar within Starred. Verify the row remains until refresh and only an unread star affects the Starred superscript. Zero counts disappear.
- [ ] Hover or focus the upper-right icons for actions and history. Compare publication and retrieval times. Restart and check history persists while synthetic flags reset.
- [ ] Use J/K for next/previous, M for read status, S for star, O for original, Enter on the headline and Escape in detail. Turn off shortcuts in navigation and test standard keyboard controls.
- [ ] With browser networking temporarily offline, attempt a change. Verify other controls unlock. Reconnect and use Check state if needed. No toggle should be replayed.
- [ ] Repeat in read-only mode and verify edit controls are absent.

- [ ] Check a wrong password fails and the owner password opens the sample reader.
- [ ] Confirm 30 of 40 unread articles initially, load the remaining ten and refresh.
- [ ] Switch between All articles, Starred and Unread. Select Business and confirm its filter persists across refresh.
- [ ] Check future dates and Chinese text. Open a headline with Enter and close with Escape. Confirm focus, scroll position and unread state are preserved.
- [ ] Check the Original link targets example.com. It opens externally only on explicit selection.
- [ ] Narrow to 360 px and check navigation, wrapping, focus and touch controls.
- [ ] Sign out and reload. Confirm articles require authentication again.

## Limits

The synthetic adapter runs HTTPX MockTransport against mock.invalid. Categories come from tests/fixtures/categories.json. Only the local owner password hash, sample safety flags and data directory are used. The reader currently uses Sydney time, 30 entries per page and publication order. The arrow and O shortcut open the publisher in a new tab without a referrer. The Reader strips recognized RSS and campaign parameters and preserves up to three numeric id, article_id, page or p parameters. Only section, comments and top fragments are retained. Embedded login information, unknown query keys, unsupported fragments and unsafe schemes disable the link. Hover or focus the disabled arrow for an explanation. Text extraction caps input at 500,000 characters. The sample adapter makes no live requests.

Dependency versions are locked in backend/uv.lock and frontend/package-lock.json. Preserve third-party license notices when distributing builds, including Lucide icon notices. No distribution or deployment is part of this phase.

## Phase 1B.3A offline write tests

All automated tests force synthetic sources and skip the private dotenv file. From backend run the virtual environment Python with `-m pytest tests/test_writes.py`. Build the frontend before running `npm.cmd run test:e2e` in frontend. Playwright starts its own loopback processes. Port 8084 serves a synthetic account with one allowed test entry. No key or live connection is needed.

### Write gates and rollback

Keep READER_WRITE_MODE disabled, READER_ALLOW_LIVE_WRITES false and the test ID empty. Live reads keep their separate opt-in. Use a fresh dedicated development credential before any future authorized live verification. Never copy a key into a command, report or fixture.

Both write modes require a verified development origin, build, username and pinned MINIFLUX_EXPECTED_USER_ID, explicit live reads and writes, and read-only, mock and preview flags off. Verification additionally requires READER_WRITE_TEST_ENTRY_ID and a matching process-only READER_VERIFY_WRITE_APPROVAL value of the form `dev:<numeric-account>:<entry>` supplied before dotenv loading. This interlock is not authorization. Interactive mode rejects verification options. Run only one process against a private persistent data directory. A process restart resets in-memory locks and the sequence counter. Do not restart to repeat a test.

The verification sequence starts with an unread, unstarred article. Mark read, restore unread, star, then restore unstarred. Verify each state and counters before continuing. The API exercise helper is internal and never runs on startup. The browser test uses a separate approval and process. External changes can still race a read and PUT. Pause competing clients. A restored state cannot undo authentication logs or modification timestamps.

If verification stops with `miniflux/pending-verification.json` under READER_DATA_DIR, keep the file and the same data directory. Write-enabled startup will refuse to continue. Stop writes, inspect the recorded account, article, baseline and step, and obtain authorization for read-only reconciliation. Never replay an ambiguous change. Restore only a confirmed test-induced difference under explicit approval. After independent confirmation of both baseline fields, archive the record privately before another authorized test. Stopping the process does not restore upstream state.

To return to read-only operation, stop the server, disable writes, set read-only true, clear both verification options and restart. No upstream migration is needed. Back up local databases with the process stopped. Existing sample history stays in place.

## Interactive performance checks

The optimized backend and compiled frontend must run together. Restart the existing local backend after rebuilding, then reload the tab. No new configuration or database migration is required. For offline regression testing, run the frontend build, unit and Playwright suites. The isolated interactive test uses loopback port 8085 with MockTransport and a temporary history directory.

- [ ] Confirm the icon stays pending through article read-back and unlocks while the count request is held open.
- [ ] Confirm a burst of changes produces one final counter refresh. Switching scope must discard late results.
- [ ] Confirm failed history or counter work leaves confirmed state intact and reports a warning.
- [ ] For any separately approved live benchmark, record cold and warm timings separately, verify the approved baseline and confirm restoration. Controlled verification mode retains additional synchronous checks and does not measure the interactive path.
