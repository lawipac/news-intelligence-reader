"""Real routing and session code with both upstream boundaries mocked."""

import base64
import json

import httpx
import pytest

from app.live_accounts import NAMES, LiveAccounts
from app.mock_miniflux import initial, preview_fixture
from app.multi import create
from app.review_fixtures import mock_voice


class Server:
    def __init__(self):
        self.keys = {}
        self.puts = []
        self.mismatch = False
        self.roles = {3: True, 4: False}
        self.rows = {
            uid: [dict(item, user_id=uid) for item in initial] for uid in NAMES
        }

    def __call__(self, r):
        path = r.url.path
        if "authorization" in r.headers:
            user = (
                base64.b64decode(r.headers["authorization"].split()[1])
                .decode()
                .split(":")[0]
            )
            uid = 3 if user == "dev" else 4
        else:
            uid = next(
                (
                    i
                    for i, k in self.keys.items()
                    if k["token"] == r.headers.get("x-auth-token")
                ),
                None,
            )
        if not uid:
            return httpx.Response(401)
        if path == "/v1/api-keys":
            if r.method == "POST":
                assert uid not in self.keys
                self.keys[uid] = {
                    "id": uid,
                    "description": "reader-app",
                    "token": f"example-{uid}",
                    "user_id": uid,
                }
                return httpx.Response(201, json=self.keys[uid])
            return httpx.Response(
                200, json=[self.keys[uid]] if uid in self.keys else []
            )
        if path == "/v1/me" or path.startswith("/v1/users/"):
            if path.startswith("/v1/users/"):
                assert uid == 3
                uid = 4 if path.endswith("dev2") else 3
            return httpx.Response(
                200,
                json={"username": NAMES[uid], "id": uid, "is_admin": self.roles[uid]},
            )
        if r.method == "PUT":
            assert path == "/v1/entries"
            self.puts.append(uid)
            req = json.loads(r.content)
            idx = req.pop("entry_ids")[0]
            next(row for row in self.rows[uid] if row["id"] == idx).update(req)
            return httpx.Response(204)
        assert path != "/v1/users"
        return preview_fixture(r, self.rows[3 if self.mismatch else uid])


@pytest.mark.anyio
async def test_live_routing(tmp_path, monkeypatch):
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    server = Server()
    transport = httpx.MockTransport(server)
    root = tmp_path / "multi"
    registry = LiveAccounts(root, tmp_path / "keys", transport)
    registry.test_transport = transport
    registry.media_transport = httpx.MockTransport(mock_voice)
    app = create(root, registry=registry)
    origin = "http://127.0.0.1:8080"
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=origin,
            headers={"origin": origin, "x-reader": "1"},
        ) as c,
    ):

        async def login(name):
            r = await c.post(
                "/api/auth/login",
                json={"username": name, "password": "sample", "remember": True},
            )
            if r.is_success:
                c.headers["x-reader-device"] = r.json()["device"]
            return r

        assert (await login("other")).status_code == 403
        assert not server.keys
        assert (await login("dev")).json()["admin"]
        assert len((await c.get("/api/admin/users")).json()["users"]) == 2
        assert (await c.get("/api/connection")).json()["account"] == "dev"
        assert (await c.get("/api/counts")).is_success
        entry = (await c.get("/api/entries")).json()["items"][0]
        i = entry["id"]
        assert not (await login("dev2")).json()["admin"]
        assert (await c.get("/api/connection")).json()["account"] == "dev2"
        assert (await c.get("/api/admin/users")).status_code == 403
        assert (await c.get("/api/voice-review")).status_code == 404
        assert (await c.get("/api/entries")).is_success
        assert (
            app.state.spaces[3].audio.cache.folder
            == tmp_path / "audio/news-lawipac-dev-3-v1"
        )
        assert app.state.spaces[4].audio.cache.folder.is_relative_to(root)
        r = await c.put(
            f"/api/entries/{i}/star",
            json={
                "expected": {"status": entry["status"], "starred": entry["starred"]},
                "starred": not entry["starred"],
            },
        )
        assert r.is_success and server.puts == [4]
        server.mismatch = True
        assert (await c.get("/api/entries")).status_code == 502
        server.mismatch = False
        await login("dev")
        assert (await c.get(f"/api/entries/{i}")).json()["starred"] == entry["starred"]
        server.roles[3] = False
        assert (await c.get("/api/admin/users")).status_code == 403
        del server.keys[3]
        assert (await c.get("/api/entries")).status_code == 401
        assert (await login("dev")).is_success
        assert (await c.get("/api/entries")).is_success
