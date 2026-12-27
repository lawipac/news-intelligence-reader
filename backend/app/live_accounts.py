"""Loopback-only two-account deployment. No fallback to a shared credential."""

import asyncio
import json
import os
import time
from collections import defaultdict
from pathlib import Path

import httpx
from fastapi import HTTPException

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
        self.client = httpx.Client(
            base_url=ORIGIN + "/v1/",
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(8, connect=4),
        )
        self._open_store(root / "accounts.sqlite", threaded=True)

    def call(self, path, auth=None, token=None, body=None):
        if path not in {"me", "api-keys", "users/dev", "users/dev2"} or (
            body is not None
            and (path != "api-keys" or body != {"description": APP} or not auth)
        ):
            raise HTTPException(403, "Operation disabled")
        try:
            with self.client.stream(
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
                for chunk in r.iter_bytes():
                    if len(buf) + len(chunk) > 1000000:
                        raise HTTPException(502, "Oversized account response")
                    buf.extend(chunk)
                result = json.loads(buf)
        except (httpx.HTTPError, ValueError, UnicodeError):
            raise HTTPException(503, "Miniflux unavailable") from None
        if path == "me":
            user = checked(result)
            if auth and user["username"] != auth[0]:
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

    def directory(self, uid):
        row = self.refresh(uid, True)
        if not row["admin"]:
            raise HTTPException(403, "Administrator required")
        users = []
        for i, name in NAMES.items():
            info = self.call("users/" + name, token=self.secret(row))
            if info is None:
                continue
            user = checked(info)
            if user["id"] != i:
                raise HTTPException(403, "Account mismatch")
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
        self.expected_name = NAMES[self.account_id]
        super().__init__(Endpoint(ORIGIN, registry.secret(row)), transport)

    def current(self):
        row = self.registry.row(self.account_id)
        return bool(
            row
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
            user = checked(data)
            if user["id"] != self.account_id:
                raise IdentityError("Account mismatch")
        if path.startswith("entries/") or path.endswith("entries"):
            rows = [data] if path.startswith("entries/") else data["entries"]
            if any(item.get("user_id") != self.account_id for item in rows):
                raise IdentityError("Article account mismatch")
        return data


def live_writer(registry, row, transport=None):
    return Writer(
        AccountReader(registry, row, transport), Policy("interactive", row["uid"])
    )


def application(root: Path):
    from dotenv import load_dotenv

    from . import multi, write_policy
    from .config import flag

    load_dotenv(root / ".env", interpolate=False)
    if (
        os.getenv("MINIFLUX_URL") != ORIGIN
        or os.getenv("READER_MULTI_ACCOUNTS") != "3:dev,4:dev2"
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
    registry = LiveAccounts(folder, Path(os.environ["READER_ACCOUNT_SECRET_DIR"]))
    return multi.create(folder, registry=registry)
