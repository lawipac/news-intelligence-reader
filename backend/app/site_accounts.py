"""Permanent Reader access for authenticated Miniflux identities."""

import asyncio

from fastapi import HTTPException

from .accounts import identity
from .staged_management import ManagedAccounts
from .subscriptions import require


def reserved(username):
    return username.strip().casefold() == "reader-provisioner"


class SiteAccess:
    """Default allow after authentication, with durable per-ID Reader suspensions."""

    def __init__(self, db):
        self.db = db

    def __contains__(self, uid):
        return (
            type(uid) is int
            and uid > 0
            and not self.db.execute(
                "SELECT 1 FROM reader_admission WHERE uid=? AND enabled=0", (uid,)
            ).fetchone()
        )


class SiteAccounts(ManagedAccounts):
    site = True

    @staticmethod
    def check_identity(value):
        user = identity(value)
        require(not reserved(user["username"]), "Sign in required", 401)
        return user

    def __init__(self, root, secret_root, transport=None):
        super().__init__(root, secret_root, transport)
        self.setup_management({})
        self.allow = SiteAccess(self.db)

    def admission(self, target, enabled):
        self.db.execute(
            "INSERT OR REPLACE INTO reader_admission VALUES(?,?,?)",
            (target, enabled, self.clock()),
        )
        self.cache.pop(target, None)

    async def authenticate(self, data):
        # Resolve the authenticated ID before serializing key recovery for that ID.
        if ":" in data.username or reserved(data.username):
            raise HTTPException(401, "Sign in required")
        user = await asyncio.to_thread(self.call, "me", (data.username, data.password))
        return await self.locked(user["id"], self.login_verified, data, user)

    def directory(self, uid, force=False):
        row = self.refresh(uid, True)
        require(row["admin"], "Administrator required", 403)
        raw = self.portal.call(self.exchange, "users", "GET", None, self.secret(row))
        require(isinstance(raw, list), "Invalid directory", 502)
        users = [identity(u) for u in raw]
        require(
            any(u["id"] == uid and u["is_admin"] for u in users),
            "Administrator required",
            403,
        )
        return [u for u in users if not reserved(u["username"])]
