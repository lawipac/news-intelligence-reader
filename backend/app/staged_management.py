"""Shared Miniflux management transport and isolated two-account review registry."""

import asyncio
import ipaddress
import json
import re
import secrets
import socket
import sqlite3
from contextlib import closing
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from .accounts import Accounts
from .live_accounts import NAMES, LiveAccounts
from .management import ManagementStore
from .subscriptions import checked_url, require


async def public_host(url):
    host = urlsplit(checked_url(url)).hostname
    try:
        records = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM),
            4,
        )
    except (OSError, TimeoutError):
        raise HTTPException(422, "Cannot resolve this feed host.") from None
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        require(
            address.is_global and not address.is_multicast,
            "Public feed hosts only",
            422,
        )
    require(records, "Unknown host", 422)


class ManagedAccounts(ManagementStore, LiveAccounts):
    def authorize(self, uid, path, method, body):
        self.admitted(uid)
        if method == "GET":
            require(
                re.fullmatch(
                    r"me|categories(?:\?counts=true|/[1-9]\d*/feeds)?|feeds(?:/counters|/[1-9]\d*)?",
                    path,
                ),
                "Read outside review",
                403,
            )
            return
        if method == "PUT" and path == f"users/{uid}":
            require(set(body) == {"language", "timezone"}, "Profile settings only", 403)
            return
        if method == "POST" and path in {"discover", "feeds", "categories"}:
            allowed = {
                "discover": {"url"},
                "feeds": {"feed_url", "category_id"},
                "categories": {"title", "hide_globally"},
            }
            require(set(body) <= allowed[path], "Unsupported fields", 403)
            if path != "categories":
                checked_url(body.get("url") or body.get("feed_url"))
            return
        if (
            method == "PUT"
            and re.fullmatch(r"feeds(?:/[1-9]\d*)?/refresh", path)
            and not body
        ):
            return
        require(
            method in {"PUT", "DELETE"}
            and re.fullmatch(r"(feeds|categories)/[1-9]\d*", path),
            "Unsupported management operation",
            403,
        )
        if method == "PUT":
            fields = {"title", "hide_globally"}
            if path.startswith("feeds/"):
                fields.update({"category_id", "feed_url", "disabled"})
            require(body and set(body) <= fields, "Unsupported fields", 403)
            if "feed_url" in body:
                checked_url(body["feed_url"])

    def upstream(self, uid, path, method="GET", body=None):
        if path == "users" and method == "GET":
            return self.directory(uid, True)
        self.authorize(uid, path, method, body)
        row = self.refresh(uid, method != "GET")
        if not self.site:
            require(row["username"] == NAMES[uid], "Account mismatch", 403)
        result = self.portal.call(self.exchange, path, method, body, self.secret(row))
        if path == "me":
            require(self.check_identity(result)["id"] == uid, "Account mismatch", 403)
        return result

    async def exchange(self, path, method, body, key):
        if body and (url := body.get("url") or body.get("feed_url")):
            await public_host(url)
        try:
            async with self.client.stream(
                method, path, json=body, headers={"X-Auth-Token": key}
            ) as r:
                if r.status_code == 204:
                    return None
                if r.status_code not in (200, 201):
                    raise HTTPException(
                        r.status_code
                        if r.status_code in (400, 401, 403, 404, 409, 429)
                        else 502,
                        "Operation unconfirmed. Refresh before retrying.",
                    )
                data = bytearray()
                async for chunk in r.aiter_bytes():
                    data.extend(chunk)
                    require(len(data) <= 4000000, "Oversized response", 502)
                require(
                    key.encode() not in data, "Unexpected credential in response", 502
                )
                return json.loads(data)
        except (ValueError, httpx.HTTPError):
            raise HTTPException(
                503, "Outcome uncertain. Refresh before retrying."
            ) from None


class Stage(ManagedAccounts):
    staged = True

    def __init__(self, root, transport=None):
        marker = root / ".reader-3h18"
        if root.exists() and any(root.iterdir()) and not marker.is_file():
            raise ValueError("Dedicated staging directory required")
        root.mkdir(parents=True, exist_ok=True)
        marker.touch()
        super().__init__(root, root, transport)
        self.setup_management(dict.fromkeys(NAMES, True))
        self.test_transport = transport
        self.media_transport = transport

    def seed(self, uid, kid, key):
        nonce = secrets.token_bytes(12)
        encrypted = nonce + self.vault.encrypt(nonce, key.encode(), self.aad(uid, kid))
        self.db.execute(
            "INSERT INTO accounts(uid,workspace,username,admin,ciphertext,kid,checked) VALUES(?,?,?,?,?,?,0) ON CONFLICT(uid) DO UPDATE SET kid=excluded.kid,ciphertext=excluded.ciphertext,checked=0",
            (uid, secrets.token_hex(16), NAMES[uid], 0, encrypted, kid),
        )

    def provision(self, uid, auth):
        raise HTTPException(403, "Review requires an existing valid Reader key")


def import_credentials(registry, store, master):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    source = object.__new__(Accounts)
    source.instance = registry.instance
    source.vault = AESGCM(master.read_bytes())
    with closing(
        sqlite3.connect(store.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        for uid, name in NAMES.items():
            row = db.execute(
                "SELECT * FROM accounts WHERE uid=? AND username=?", (uid, name)
            ).fetchone()
            require(row and row["ciphertext"], "Existing credentials required", 403)
            registry.seed(uid, row["kid"], source.secret(row))
