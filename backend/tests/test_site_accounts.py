"""Permanent activation with non-development Miniflux identities, no network."""

import asyncio
import base64
import json

import httpx
import pytest

from app.mock_miniflux import initial, preview_fixture
from app.multi import create
from app.review_fixtures import mock_voice
from app.site_accounts import SiteAccounts


@pytest.mark.anyio
@pytest.mark.parametrize("container", [False, True])
async def test_site_accounts(tmp_path, monkeypatch, container):
    if container:
        control = tmp_path / "operations"
        control.mkdir()
        monkeypatch.setenv("READER_OPERATIONS_DIR", str(control))
        monkeypatch.setenv("READER_SECRET_DIR", str(tmp_path / "keys"))
        monkeypatch.setenv("READER_PROFILE", "container")
        monkeypatch.setenv("MINIFLUX_URL", "http://miniflux:8080")
        monkeypatch.setenv("READER_PUBLIC_URL", "https://reader.invalid")
        for name, port in (("KOKORO", 8880), ("TRANSLATION", 8881), ("MANDARIN", 8882)):
            monkeypatch.setenv(f"READER_{name}_BASE_URL", f"http://192.168.1.78:{port}")
        (tmp_path / "index.html").write_text("test")

    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    users = {
        i: {"id": i, "username": n, "is_admin": i == 42, "private": "omit"}
        for i, n in [(42, "owner"), (58, "member"), (61, "guest")]
    }
    users[73] = {"id": 73, "username": "Reader-Provisioner", "is_admin": True}
    keys = {}
    calls = []

    def mock(r):
        calls.append(r.url.path)
        if "authorization" in r.headers:
            pair = base64.b64decode(r.headers["authorization"].split()[1]).decode()
            uid = next(
                (i for i, u in users.items() if pair == u["username"] + ":sample"), None
            )
        else:
            uid = next(
                (
                    i
                    for i, k in keys.items()
                    if k["token"] == r.headers.get("x-auth-token")
                ),
                None,
            )
        if uid is None:
            return httpx.Response(401)
        path = r.url.path
        if path == "/v1/me":
            return httpx.Response(200, json=users[uid])
        if path == "/v1/users":
            assert uid == 42 and r.method == "GET"
            return httpx.Response(200, json=list(users.values()))
        if path == "/v1/api-keys":
            if r.method == "POST":
                assert uid not in keys
                keys[uid] = {
                    "user_id": uid,
                    "id": uid + 100,
                    "token": f"synthetic-key-{uid}",
                    "description": "reader-app",
                }
                return httpx.Response(201, json=keys[uid])
            return httpx.Response(200, json=[keys[uid]] if uid in keys else [])
        return preview_fixture(r, [dict(row, user_id=uid) for row in initial])

    host = "https://reader.invalid" if container else "http://127.0.0.1:8080"
    root = tmp_path / "multi"

    def build():
        t = httpx.MockTransport(mock)
        r = SiteAccounts(root, tmp_path / "keys", t)
        r.test_transport = t
        r.media_transport = httpx.MockTransport(mock_voice)
        return create(
            root, registry=r, public=host if container else None, assets=tmp_path
        )

    def client():
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=host,
            headers={"origin": host, "x-reader": "1"},
        )

    async def login(c, name, password="sample"):
        result = await c.post(
            "/api/auth/login", json={"username": name, "password": password}
        )
        if result.is_success and container:
            assert "__Host-reader=" in result.headers["set-cookie"]
            assert "Secure" in result.headers["set-cookie"]
        if result.is_success:
            c.headers["x-reader-device"] = result.json()["device"]
        return result

    app = build()
    async with (
        app.router.lifespan_context(app),
        client() as a,
        client() as b,
        client() as other,
    ):
        if container:
            assert (await a.get("/api/ready")).status_code == 200
            assert (
                await a.get("/api/health", headers={"host": "other.invalid"})
            ).status_code == 403
            assert (
                await a.post(
                    "/api/auth/login", headers={"origin": "http://reader.invalid"}
                )
            ).status_code == 403
            assert (await a.get("/api/services")).status_code == 401
        assert (await a.get("/api/health")).json() == {
            "synthetic": False,
            "version": "3H.26",
        }
        before = len(calls)
        for name in (
            "reader-provisioner",
            "Reader-Provisioner",
            " READER-PROVISIONER ",
        ):
            blocked = await login(b, name)
            assert blocked.status_code == 401 and "set-cookie" not in blocked.headers
        assert len(calls) == before
        assert app.state.registry.row(73) is None
        assert (await login(b, "member", "wrong")).status_code == 401
        assert not keys
        results = await asyncio.gather(login(b, "member"), login(other, "member"))
        assert all(x.is_success for x in results)
        assert set(keys) == {58}
        workspace = results[0].json()["workspace"]
        assert results[1].json()["workspace"] == workspace
        assert (await login(a, "owner")).json()["workspace"] != workspace
        assert (await b.get("/api/manage/users")).status_code == 403
        assert (await b.get("/api/services")).status_code == 403
        services = await a.get("/api/services")
        assert len(services.json()["providers"]) == 3
        assert "synthetic-key" not in services.text
        if container:
            assert services.json()["deployment"]["state"] == "unavailable"
            (control / "status.json").write_text(
                json.dumps(
                    {
                        "state": "deferred",
                        "at": 1800000000,
                        "revision": "a" * 40,
                        "history": [],
                        "automatic": True,
                        "rollback": True,
                        "update": True,
                        "dependencies": {
                            "English": True,
                            "Miniflux": False,
                            "private": "secret-canary",
                        },
                        "extra": "secret-canary",
                    }
                )
            )
            info = await a.get("/api/services")
            assert info.json()["deployment"]["dependencies"] == {
                "English": True,
                "Miniflux": False,
            }
            assert "secret-canary" not in info.text
            assert (await a.post("/api/listening/lease/start")).is_success
            assert not (await a.get("/api/deployment/idle")).json()["idle"]
            assert (await a.post("/api/listening/lease/release")).is_success
            assert not (await a.get("/api/deployment/idle")).json()["idle"]
            (control / "drain").touch()
            assert (await a.post("/api/listening/lease/start")).status_code == 503
            assert (await a.get("/api/ready")).is_success
            (control / "drain").unlink()
            key = tmp_path / "keys/secrets/master.v1"
            saved = key.read_bytes()
            key.unlink()
            assert (await a.get("/api/ready")).status_code == 503
            key.write_bytes(saved)
        directory = await a.get("/api/manage/users")
        assert "reader-provisioner" not in directory.text.lower()
        for action in ("access", "sessions"):
            denied = await a.post(
                f"/api/manage/account/{action}",
                json={"target": 73, "current": "sample", "enabled": True},
            )
            assert denied.status_code == 403
        assert 73 not in keys
        assert len(directory.json()) == 3 and "private" not in directory.text
        assert all(u["enabled"] for u in directory.json())
        assert (await b.get("/api/entries")).is_success
        assert (
            await a.post(
                "/api/manage/account/reset", json={"target": 58, "current": "sample"}
            )
        ).status_code == 403
        assert (
            await a.post(
                "/api/manage/account/access",
                json={"target": 58, "current": "sample", "enabled": False},
            )
        ).is_success
        assert (await b.get("/api/auth/session")).status_code == 401
        assert not app.state.spaces[58].enabled()
        assert (await login(b, "member")).status_code == 403
    users[58]["username"] = "renamed"
    app = build()
    async with app.router.lifespan_context(app), client() as a, client() as b:
        assert (await login(b, "renamed")).status_code == 403
        assert (await login(a, "owner")).is_success
        assert (
            await a.post(
                "/api/manage/account/access",
                json={"target": 58, "current": "sample", "enabled": True},
            )
        ).is_success
        assert (await login(b, "renamed")).json()["workspace"] == workspace
        assert (await login(b, "guest")).json()["workspace"] != workspace
        users[42]["is_admin"] = False
        assert (await a.get("/api/manage/users")).status_code == 403


def test_reserved_miniflux_identity():
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as denied:
        SiteAccounts.check_identity(
            {"id": 73, "username": "READER-PROVISIONER", "is_admin": True}
        )
    assert denied.value.status_code == 401
    for name in ("reader-provisioner@lawipac.com", "reader-provisioner2"):
        user = {"id": 74, "username": name, "is_admin": False}
        assert SiteAccounts.check_identity(user) == user


def test_audio_bar_opacity_preference():
    from app.multi import valid_preference

    for value in ("0", "50", "85", "100"):
        assert valid_preference("reader.barOpacity", value)
    for value in ("-1", "101", "85%", "NaN", "", "2.5"):
        assert not valid_preference("reader.barOpacity", value)
