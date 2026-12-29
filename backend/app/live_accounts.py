"""Loopback Miniflux sessions and per-account API clients."""

import asyncio
import json
import os
import time
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path

import httpx
from anyio.from_thread import start_blocking_portal
from fastapi import HTTPException

from . import deployment
from .account_timing import measure
from .accounts import APP, Accounts, identity, vault
from .config import Endpoint
from .live_miniflux import DevelopmentReader, IdentityError
from .miniflux_writer import Writer
from .write_policy import Policy

ORIGIN = "https://news.lawipac.com"
NAMES = {3: "dev", 4: "dev2"}


def checked(user):
    result = identity(user)
    if NAMES.get(result["id"]) != result["username"]:
        raise HTTPException(403, "Account is not enabled for this Reader")
    return result


class LiveAccounts(Accounts):
    instance = ORIGIN
    site = False
    check_identity = staticmethod(checked)

    def __init__(self, root, secret_root, transport=None):
        self.allow = set(NAMES)
        self.clock = time.time
        self.locks = defaultdict(asyncio.Lock)
        root.mkdir(parents=True, exist_ok=True)
        if (root / "accounts.sqlite").exists() and not (
            secret_root / "secrets/master.v1"
        ).is_file():
            raise RuntimeError("Restore the Reader key before starting")
        self.vault = vault(secret_root)
        self.directory_cache = {}
        # Keep the synchronous registry API and one long-lived AnyIO pool.
        # Only TCP handshakes race. HTTP requests (including key creation)
        # are issued once, with the original hostname for TLS and SNI.
        self.client = httpx.AsyncClient(
            limits=httpx.Limits(
                max_connections=8, max_keepalive_connections=4, keepalive_expiry=60
            ),
            event_hooks={"request": [DevelopmentReader._strip_cookies]},
            base_url=deployment.upstream() + "/v1/",
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(8, connect=4),
        )
        self._open_store(root / "accounts.sqlite", threaded=True)

        with ExitStack() as stack:
            stack.callback(self.db.close)
            self.portal = stack.enter_context(start_blocking_portal())
            stack.callback(self.portal.call, self.client.aclose)
            self.resources = stack.pop_all()

    def close(self):
        self.resources.close()

    def call(self, path, auth=None, token=None, body=None):
        if path == "me":
            stage = "password" if auth else "identity"
        elif path == "version":
            stage = "build"
        elif path == "api-keys":
            stage = "key_create" if body else "key_inventory"
        else:
            stage = "directory_user"
        with measure(stage):
            return self.portal.call(self._call, path, auth, token, body)

    async def _call(self, path, auth, token, body):
        if path not in {"me", "version", "api-keys", "users/dev", "users/dev2"} or (
            body is not None
            and (path != "api-keys" or body != {"description": APP} or not auth)
        ):
            raise HTTPException(403, "Operation disabled")
        try:
            async with self.client.stream(
                "GET" if body is None else "POST",
                path,
                auth=auth,
                headers={"X-Auth-Token": token} if token else {},
                json=body,
            ) as r:
                if r.status_code in (401, 403, 429):
                    raise HTTPException(
                        r.status_code,
                        "Sign in required"
                        if r.status_code == 401
                        else "Access unavailable",
                    )
                if r.status_code == 404 and path.startswith("users/"):
                    return None
                if r.status_code != (201 if body else 200):
                    raise HTTPException(502, "Account request failed")
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    if len(buf) + len(chunk) > 1000000:
                        raise HTTPException(502, "Oversized account response")
                    buf.extend(chunk)
                result = json.loads(buf)
        except (httpx.HTTPError, ValueError, UnicodeError):
            raise HTTPException(503, "Miniflux unavailable") from None
        if path == "me":
            user = self.check_identity(result)
            if auth and user["username"].casefold() != auth[0].casefold():
                raise HTTPException(403, "Account mismatch")
            return user
        return result

    def login(self, data):
        if data.username not in NAMES.values():
            raise HTTPException(403, "Account is not enabled for this Reader")
        return super().login(data)

    async def locked(self, uid, fn, *args):
        async with self.locks[uid]:
            task = asyncio.create_task(asyncio.to_thread(fn, *args))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                await task
                raise

    async def authenticate(self, data):
        uid = next((k for k, v in NAMES.items() if v == data.username), None)
        if not uid:
            raise HTTPException(403, "Account is not enabled for this Reader")
        return await self.locked(uid, self.login, data)

    def revoke(self, uid):
        self.directory_cache.pop(uid, None)
        super().revoke(uid)

    def directory(self, uid, force=False):
        row = self.refresh(uid, True)
        if not row["admin"]:
            self.directory_cache.pop(uid, None)
            raise HTTPException(403, "Administrator required")
        cached = self.directory_cache.get(uid)
        if force or not cached or self.clock() >= cached[0] or cached[1] != row["kid"]:
            self.directory_cache.pop(uid, None)
            token = self.secret(row)
            with measure("directory_fetch"):
                # /me just returned the administrator fields used by the
                # directory. Only the other allowlisted account needs a GET.
                identities = []
                for i, name in NAMES.items():
                    if i == uid:
                        info = {
                            "id": uid,
                            "username": row["username"],
                            "is_admin": True,
                        }
                    else:
                        info = self.call("users/" + name, token=token)
                    if info is None:
                        continue
                    user = checked(info)
                    if user["id"] != i:
                        raise HTTPException(403, "Account mismatch")
                    identities.append(user)
            self.directory_cache[uid] = (self.clock() + 30, row["kid"], identities)
        else:
            identities = cached[2]
        users = []
        for user in identities:
            i = user["id"]
            users.append(
                user
                | {
                    "provisioned": self.row(i) is not None,
                    "devices": self.db.execute(
                        "SELECT count(*) FROM sessions WHERE uid=? AND expires>?",
                        (i, self.clock()),
                    ).fetchone()[0],
                }
            )
        return users


class AccountReader(DevelopmentReader):
    def __init__(self, registry, row, transport=None):
        self.registry = registry
        self.account_id = row["uid"]
        self.expected_name = row["username"]
        super().__init__(Endpoint(deployment.upstream(), registry.secret(row)), transport)

        self.build_until = 0
        self.build_lock = asyncio.Lock()

    async def connection(self, force=False):
        # Session lookup already verified the account and immutable key.
        # Keep write and unattended identity checks on their separate paths.
        async with self.build_lock:
            if force or time.monotonic() >= self.build_until:
                self.build_until = 0
                with measure("version"):
                    try:
                        raw = await asyncio.to_thread(
                            self.registry.call, "version", None, self.endpoint.token
                        )
                    except HTTPException as exc:
                        if exc.status_code == 401 and self.current():
                            self.registry.revoke(self.account_id)
                        raise
                    build = self.validate_build(raw)
                self.version = build["version"]
                self.build_until = time.monotonic() + 3600
            if not self.current():
                raise HTTPException(401, "Sign in required")
            return {"account": self.expected_name, "version": self.version}

    def current(self):
        row = self.registry.row(self.account_id)
        if row and self.registry.site:
            self.expected_name = row["username"]
        return bool(
            row
            and self.account_id in self.registry.allow
            and row["ciphertext"]
            and self.registry.secret(row) == self.endpoint.token
        )

    async def get(self, path, **params):
        if not self.current():
            raise HTTPException(401, "Sign in required")
        try:
            data = await super().get(path, **params)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401 and self.current():
                self.registry.revoke(self.account_id)
            raise
        if path == "me":
            user = self.registry.check_identity(data)
            if user["id"] != self.account_id:
                raise IdentityError("Account mismatch")
            self.expected_name = user["username"]
        if path.startswith("entries/") or path.endswith("entries"):
            rows = [data] if path.startswith("entries/") else data["entries"]
            if any(item.get("user_id") != self.account_id for item in rows):
                raise IdentityError("Article account mismatch")
        return data


def live_writer(registry, row, transport=None):
    return Writer(
        AccountReader(registry, row, transport),
        Policy(
            "interactive",
            row["uid"],
        ),
    )


def application(root: Path):
    from dotenv import load_dotenv

    from . import multi, write_policy
    from .config import flag

    load_dotenv(root / ".env", interpolate=False)
    if (
        os.getenv("MINIFLUX_URL") != ORIGIN
        or os.getenv("READER_MULTI_ACCOUNTS") not in {"3:dev,4:dev2", "all"}
        or os.getenv("READER_WRITE_MODE") != "interactive"
        or write_policy.journal().exists()
        or not flag("READER_ENABLE_LIVE_READS", "false")
        or not flag("READER_ALLOW_LIVE_WRITES", "false")
        or flag("READER_MOCK_MODE", "true")
        or flag("READER_READ_ONLY", "true")
        or os.getenv("READER_DATA_DIR")
    ):
        raise RuntimeError("Live account configuration unavailable")
    folder = root / "data" / "multi"
    cls = LiveAccounts
    if os.environ["READER_MULTI_ACCOUNTS"] == "all":
        from .site_accounts import SiteAccounts

        cls = SiteAccounts
    registry = cls(folder, Path(os.environ["READER_ACCOUNT_SECRET_DIR"]))
    return multi.create(folder, registry=registry)
