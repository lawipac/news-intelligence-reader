"""Synthetic Miniflux 2.3.5 and silent audio. No sockets or external credentials."""

import base64
import io
import json
import secrets
import sqlite3
import wave

import httpx
from fastapi import HTTPException

from . import mock_miniflux as mock
from .miniflux import ReaderSource
from .review_translations import sample_result

PASSWORD = "reader-demo"


class Fixture:
    def __init__(self, folder):
        self.people = {
            i: {"id": i, "username": name, "is_admin": i == 1}
            for i, name in enumerate(
                [
                    "alice",
                    "bob",
                    "charlie",
                    "dana",
                    "eve",
                    "frank",
                    "grace",
                    "henry",
                    "iris",
                    "jo",
                    "kim",
                ],
                1,
            )
        }
        self.db = sqlite3.connect(folder / "synthetic.sqlite", isolation_level=None)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS keys(id INTEGER PRIMARY KEY, user_id INTEGER, description TEXT COLLATE NOCASE, token TEXT, UNIQUE(user_id,description));
        CREATE TABLE IF NOT EXISTS states(uid INTEGER,id INTEGER,status TEXT,starred INTEGER,PRIMARY KEY(uid,id));
        """)
        self.db.row_factory = sqlite3.Row
        self.basic = True
        self.down = False
        self.lost = False
        self.transport = httpx.MockTransport(self.handle)

    def handle(self, r):
        if self.down:
            raise httpx.ConnectError("Synthetic outage")
        assert r.url.host == "mock.invalid"
        uid = None
        if self.basic and "authorization" in r.headers:
            pair = base64.b64decode(r.headers["authorization"].split()[1]).decode()
            uid = (
                self.credentials(pair)
                if hasattr(self, "credentials")
                else next(
                    (
                        i
                        for i, u in self.people.items()
                        if pair == u["username"] + ":" + PASSWORD
                    ),
                    None,
                )
            )
        elif "x-auth-token" in r.headers:
            row = self.db.execute(
                "SELECT user_id FROM keys WHERE token=?", (r.headers["x-auth-token"],)
            ).fetchone()
            if row:
                uid = row[0]
        if uid not in self.people:
            return httpx.Response(401)
        path = r.url.path
        if path == "/v1/me":
            return httpx.Response(200, json=self.people[uid])
        if path == "/v1/users" and r.method == "GET":
            if not self.people[uid]["is_admin"]:
                return httpx.Response(403)
            return httpx.Response(200, json=list(self.people.values()))
        if path == "/v1/api-keys":
            if r.method == "GET":
                return httpx.Response(
                    200,
                    json=[
                        dict(k)
                        for k in self.db.execute(
                            "SELECT * FROM keys WHERE user_id=?", (uid,)
                        )
                    ],
                )

            name = json.loads(r.content)["description"]
            try:
                row = self.db.execute(
                    "INSERT INTO keys(user_id,description,token) VALUES(?,?,?) RETURNING *",
                    (uid, name, secrets.token_hex(32)),
                ).fetchone()
            except sqlite3.IntegrityError:
                return httpx.Response(400)
            if self.lost:
                self.lost = False
                raise httpx.ReadTimeout("Simulated lost acknowledgement")
            return httpx.Response(201, json=dict(row))
        if hasattr(self, "dispatch"):
            return self.dispatch(r, uid)
        return mock.fixture(r, self.rows(uid))

    def rows(self, uid):
        states = {
            k["id"]: {"status": k["status"], "starred": bool(k["starred"])}
            for k in self.db.execute("SELECT * FROM states WHERE uid=?", (uid,))
        }
        return [row | states.get(row["id"], {}) | {"url": None} for row in mock.initial]


class Library(ReaderSource):
    preview = False

    def __init__(self, accounts, fixture, uid):
        self.accounts = accounts
        self.fixture = fixture
        self.uid = uid

    async def get(self, path, **params):
        row = self.accounts.refresh(self.uid)
        url = httpx.URL(path, params=params)
        try:
            return self.accounts.call(str(url), token=self.accounts.secret(row))
        except HTTPException as exc:
            if exc.status_code in (401, 403):
                self.accounts.revoke(self.uid)
            raise

    async def counts(self, category=None, refresh=False):
        return mock.counts(self.fixture.rows(self.uid))

    def save(self, item, field, value):
        values = item.model_dump() | {field: value}
        self.fixture.db.execute(
            "INSERT OR REPLACE INTO states VALUES(?,?,?,?)",
            (self.uid, item.id, values["status"], values["starred"]),
        )


def mock_voice(request):
    path = request.url.path
    if path.endswith("revision"):
        return httpx.Response(200, json={"revision": "1" * 64})
    if path == "/health":
        return httpx.Response(
            200,
            json={
                "sample_rate": 24000,
                "device": "mock",
                "gpu": None,
                "voices": 1,
                "precision": "mock",
            },
        )
    if path == "/v1/voices":
        return httpx.Response(200, json={"voices": ["bf_alice", "bf_emma"]})
    if path == "/v1/translate":
        data = json.loads(request.content)
        try:
            result = sample_result((data["title"], data["excerpt"]), data["model"])
        except (KeyError, ValueError):
            return httpx.Response(422, json={"detail": "Unknown review sample"})
        return httpx.Response(200, json=result.model_dump())
    if request.url.port == 8881 and path == "/v1/health":
        return httpx.Response(200, json={"api": 1, "ready": True})
    if request.url.port == 8881 and path == "/v1/capabilities":
        return httpx.Response(200, json={"primary": "Qwen3-8B", "target": "zh-Hans"})
    if path == "/v1/capabilities":
        return httpx.Response(
            200,
            json={
                "voices": {
                    "ko": ["zm_yunyang"],
                    "default": ["ZH"],
                    "17": ["Serena"],
                    "06": ["Serena"],
                },
                "rate": 24000,
            },
        )
    if path == "/v1/health":
        return httpx.Response(200, json={"device": "mock"})
    assert path in ("/v1/audio/speech", "/v1/synthesize")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", ""))
        f.writeframes(bytes([1]) + bytes(479999))
    return httpx.Response(
        200,
        content=buf.getvalue(),
        headers={"content-type": "audio/wav", "X-Narration-ID": "2" * 64},
    )
