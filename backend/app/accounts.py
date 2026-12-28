"""Single-process account registry. The preview accepts only mock transports."""

import hashlib
import os
import secrets
import sqlite3
import time
from pathlib import Path
from uuid import uuid4

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictBool

from .account_timing import measure

INSTANCE = "https://mock.invalid"
APP = "reader-app"


class Login(BaseModel, extra="forbid"):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=512, repr=False)
    remember: StrictBool = False


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def identity(value):
    if (
        not isinstance(value, dict)
        or type(value.get("id")) is not int
        or value["id"] <= 0
        or not isinstance(value.get("username"), str)
        or not value["username"]
        or type(value.get("is_admin")) is not bool
    ):
        raise HTTPException(502, "Invalid account identity")
    return {k: value[k] for k in ("id", "username", "is_admin")}


def vault(root: Path):
    path = root / "secrets" / "master.v1"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        if (root / "accounts.sqlite").exists():
            raise RuntimeError("Missing credential key")
        with os.fdopen(
            os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
        ) as f:
            f.write(secrets.token_bytes(32))
    return AESGCM(path.read_bytes())


class Accounts:
    instance = INSTANCE

    def __init__(self, root, transport, allow=None, clock=time.time):
        if not isinstance(transport, httpx.MockTransport):
            raise TypeError("Offline only")
        self.clock = clock
        self.allow = allow
        self.vault = vault(root)
        self.client = httpx.Client(
            transport=transport,
            base_url=INSTANCE,
            trust_env=False,
            follow_redirects=False,
        )
        self._open_store(root / "accounts.sqlite")

    def _open_store(self, path, *, threaded=False):
        self.db = sqlite3.connect(
            path, isolation_level=None, check_same_thread=not threaded
        )
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS accounts(
        uid INTEGER PRIMARY KEY, workspace TEXT UNIQUE, username TEXT, admin INTEGER,
        ciphertext BLOB, kid INTEGER, checked REAL, settings TEXT DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS sessions(
        hash TEXT PRIMARY KEY, uid INTEGER, device TEXT UNIQUE, started REAL, expires REAL);
        CREATE INDEX IF NOT EXISTS by_account ON sessions(uid);
        """)

    def close(self):
        self.client.close()
        self.db.close()

    def call(self, path, auth=None, token=None, body=None):
        try:
            r = self.client.request(
                "POST" if body else "GET",
                "/v1/" + path,
                auth=auth,
                headers={"X-Auth-Token": token} if token else {},
                json=body,
            )
            if r.status_code == 404:
                raise HTTPException(404, "Resource unavailable")
            if r.status_code in (401, 403, 429):
                raise HTTPException(
                    r.status_code,
                    "Authentication unavailable"
                    if r.status_code == 429
                    else "Sign in required",
                )
            if r.status_code not in ((201,) if body else (200,)):
                raise HTTPException(502, "Account request failed")
            return r.json()
        except (httpx.HTTPError, ValueError, UnicodeError):
            raise HTTPException(503, "Account service unavailable") from None

    def admitted(self, uid):
        if self.allow is not None and uid not in self.allow:
            raise HTTPException(403, "Reader access unavailable")

    def row(self, uid):
        return self.db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone()

    def aad(self, uid, kid):
        return f"v1:{self.instance}:{uid}:{kid}:{APP}".encode()

    def secret(self, row):
        data = row["ciphertext"]
        if not data:
            raise HTTPException(401, "Sign in required")
        try:
            return self.vault.decrypt(
                data[:12], data[12:], self.aad(row["uid"], row["kid"])
            ).decode()
        except (InvalidTag, ValueError):
            raise HTTPException(401, "Sign in required") from None

    def find(self, uid, auth):
        keys = self.call("api-keys", auth=auth)
        if not isinstance(keys, list) or any(
            not isinstance(k, dict)
            or k.get("user_id") != uid
            or not isinstance(k.get("description"), str)
            for k in keys
        ):
            raise HTTPException(502, "Invalid key inventory")
        matched = [k for k in keys if k["description"].casefold() == APP]
        if len(matched) > 1:
            raise HTTPException(409, "Ambiguous application key")
        return matched[0] if matched else None

    def provision(self, uid, auth):
        key = self.find(uid, auth)
        if key is None:
            try:
                key = self.call("api-keys", auth=auth, body={"description": APP})
            except HTTPException as exc:
                if exc.status_code not in (502, 503):
                    raise
                key = self.find(uid, auth)
                if key is None:
                    raise
        if (
            not isinstance(key, dict)
            or key.get("user_id") != uid
            or str(key.get("description")).casefold() != APP
            or type(key.get("id")) is not int
            or key["id"] <= 0
            or not isinstance(key.get("token"), str)
            or not key["token"]
        ):
            raise HTTPException(502, "Invalid application key")
        return key["id"], key["token"]

    def verify(self, uid, token):
        user = identity(self.call("me", token=token))
        if user["id"] != uid:
            raise HTTPException(401, "Account mismatch")
        return user

    # Serial on the preview loop or inside a per-account live lock.
    def login(self, data):
        auth = (data.username, data.password)
        user = identity(self.call("me", auth=auth))
        return self.login_verified(data, user)

    def login_verified(self, data, user):
        auth = (data.username, data.password)
        uid = user["id"]
        self.admitted(uid)
        row = self.row(uid)
        token = None
        if row:
            try:
                candidate = self.secret(row)
                self.verify(uid, candidate)
                token = candidate
                kid = row["kid"]
            except HTTPException as e:
                if e.status_code != 401:
                    raise
                self.revoke(uid)
        if token is None:
            kid, token = self.provision(uid, auth)
            self.verify(uid, token)
            nonce = secrets.token_bytes(12)
            encrypted = nonce + self.vault.encrypt(
                nonce, token.encode(), self.aad(uid, kid)
            )
        else:
            encrypted = row["ciphertext"]
        with measure("local_session"):
            return self._save_session(data, user, kid, encrypted)

    def _save_session(self, data, user, kid, encrypted):
        uid = user["id"]
        now = self.clock()
        self.db.execute(
            """INSERT INTO accounts(uid,workspace,username,admin,ciphertext,kid,checked)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET username=excluded.username,
        admin=excluded.admin,ciphertext=excluded.ciphertext,kid=excluded.kid,checked=excluded.checked""",
            (uid, uuid4().hex, user["username"], user["is_admin"], encrypted, kid, now),
        )
        self.admitted(uid)
        raw = secrets.token_urlsafe(32)
        ttl = 2592000 if data.remember else 43200
        self.db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        self.db.execute(
            "INSERT INTO sessions VALUES(?,?,?,?,?)",
            (digest(raw), uid, uuid4().hex, now, now + ttl),
        )
        return raw, ttl

    def revoke(self, uid):
        self.db.execute("DELETE FROM sessions WHERE uid=?", (uid,))
        self.db.execute(
            "UPDATE accounts SET ciphertext=NULL,admin=0 WHERE uid=?", (uid,)
        )

    def refresh(self, uid, fresh=False):
        self.admitted(uid)
        row = self.row(uid)
        if not row or not row["ciphertext"]:
            raise HTTPException(401, "Sign in required")
        if fresh or self.clock() - row["checked"] >= 900:
            try:
                user = self.verify(uid, self.secret(row))
            except HTTPException as exc:
                if exc.status_code in (401, 403):
                    self.revoke(uid)
                raise
            self.db.execute(
                "UPDATE accounts SET username=?,admin=?,checked=? WHERE uid=?",
                (user["username"], user["is_admin"], self.clock(), uid),
            )
        return self.row(uid)

    def session(self, raw, fresh=False):
        s = self.db.execute(
            "SELECT * FROM sessions WHERE hash=? AND expires>?",
            (digest(raw), self.clock()),
        ).fetchone()
        if not s:
            raise HTTPException(401, "Sign in required")
        row = self.refresh(s["uid"], fresh)
        return dict(row) | dict(s)

    def directory(self, uid):
        row = self.refresh(uid, True)
        if not row["admin"]:
            raise HTTPException(403, "Administrator required")
        users = self.call("users", token=self.secret(row))
        if not isinstance(users, list):
            raise HTTPException(502, "Invalid user directory")
        return [
            identity(u)
            | {
                "provisioned": self.row(u["id"]) is not None,
                "devices": self.db.execute(
                    "SELECT COUNT(*) FROM sessions WHERE uid=? AND expires>?",
                    (u["id"], self.clock()),
                ).fetchone()[0],
            }
            for u in users
        ]
