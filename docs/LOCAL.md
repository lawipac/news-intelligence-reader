# Phase 1A local reader

Use PowerShell at the repository root. Tested with Node 24, npm, Python 3.12 and uv on Windows. Dependency installation needs package registry access. Runtime and tests use synthetic data only. No Miniflux or provider configuration is needed.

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
uv run python password.py
uv run uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Open http://127.0.0.1:8080 in Firefox. Use a unique local password (12–512 characters). The setup command creates or updates READER_PASSWORD_HASH in the ignored root .env. Keep this file private. Repeat the password command with the server stopped to change the password. No default account password is provided.

Run one process on a trusted local machine. Sessions expire after eight hours or on restart. The local HTTP cookie is HttpOnly and SameSite Strict. Use only loopback, since other services sharing the host can receive cookies. HTTPS with Secure cookies and separate approval are prerequisites for deployment. Stop with Ctrl+C to roll back. No migration or upstream change is involved.

For frontend development, optionally run npm.cmd run dev from frontend in a second terminal with the backend running. Use http://127.0.0.1:5173. Rebuild for the compiled view.

## Checks

From backend with the environment above, run the following. Browser installation is a one-time download. The browser suite starts its own loopback process on 8081 using an isolated synthetic login.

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

- [ ] Check a wrong password fails and the owner password opens the sample reader.
- [ ] Confirm 30 of 40 unread articles initially, load the remaining ten and refresh.
- [ ] Switch between All articles, Starred and Unread. Select Business and confirm its filter persists across refresh.
- [ ] Check future dates and Chinese text. Open a headline with Enter and close with Escape. Confirm focus, scroll position and unread state are preserved.
- [ ] Check the Original link targets example.com. It opens externally only on explicit selection.
- [ ] Narrow to 360 px and check navigation, wrapping, focus and touch controls.
- [ ] Sign out and reload. Confirm articles require authentication again.

## Limits

The synthetic adapter runs HTTPX MockTransport against mock.invalid. Categories come from tests/fixtures/categories.json. Mock and read-only flags must stay true. Other proposed environment settings are reserved. The reader currently uses Sydney time, 30 entries per page and publication order. Links with query strings, fragments or embedded login information are withheld. Text extraction caps input at 500,000 characters. No live compatibility or provider functionality is claimed.

Dependency versions are locked in backend/uv.lock and frontend/package-lock.json. Preserve third-party license notices when distributing builds, including Lucide icon notices. No distribution or deployment is part of this phase.
