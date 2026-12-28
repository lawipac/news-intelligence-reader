import httpx
import pytest
from fastapi import HTTPException

from app.multi import create
from app.staged_management import Stage, public_host
from tests.test_live_accounts import Server


@pytest.mark.anyio
async def test_review(tmp_path, monkeypatch):
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    server = Server()
    for uid in (3, 4):
        server.keys[uid] = {"token": f"synthetic-{uid}"}

    def mock(req):
        if req.url.path == "/v1/categories" and req.method == "POST":
            assert req.headers["x-auth-token"] == "synthetic-4"
            return httpx.Response(201, json={"id": 89})
        return server(req)

    root = tmp_path / "stage"
    r = Stage(root, httpx.MockTransport(mock))
    for uid in (3, 4):
        r.seed(uid, uid, server.keys[uid]["token"])
    app = create(root, registry=r)
    host = "http://127.0.0.1:8095"
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=host,
            headers={"origin": host, "x-reader": "1"},
        ) as c,
    ):

        async def login(name):
            p = await c.post(
                "/api/auth/login", json={"username": name, "password": "sample"}
            )
            if p.is_success:
                c.headers["x-reader-device"] = p.json()["device"]
            return p

        assert (await login("other")).status_code == 403
        profile = (await login("dev")).json()
        assert all(profile[k] for k in ("editable", "audio", "translation", "mandarin"))
        assert len((await c.get("/api/manage/users")).json()) == 2
        for path, data in [
            ("account/reset", {}),
            ("account/access", {"target": 1}),
        ]:
            assert (await c.post("/api/manage/" + path, json=data)).status_code == 403
        assert (await login("dev2")).is_success
        assert (await c.get("/api/manage/users")).status_code == 403
        entry = (await c.get("/api/entries")).json()["items"][0]
        expected = {k: entry[k] for k in ("status", "starred")}
        assert (
            await c.put(
                f"/api/entries/{entry['id']}/star",
                json={"expected": expected, "starred": not entry["starred"]},
            )
        ).is_success
        assert app.state.spaces[3].folder != app.state.spaces[4].folder
        assert all(w.folder.is_relative_to(root) for w in app.state.spaces.values())
        for args in [
            ("users/3", "PUT", {}),
            ("users/4", "PUT", {"password": "blocked"}),
            ("feeds/1", "PUT", {"headers": "blocked"}),
            ("discover", "POST", {"url": "http://127.0.0.1/feed"}),
            (
                "feeds",
                "POST",
                {"feed_url": "https://user:pw@example.invalid/feed", "category_id": 13},
            ),
        ]:
            with pytest.raises(HTTPException):
                r.authorize(4, *args)
        for uid in (3, 4):
            r.authorize(
                uid,
                "feeds",
                "POST",
                {
                    "feed_url": "https://www.smh.com.au/rss/property.xml",
                    "category_id": 13,
                },
            )
            r.authorize(uid, "feeds/1", "PUT", {"title": "Property"})
            r.authorize(uid, "categories", "POST", {"title": "Property"})
        assert r.upstream(4, "categories", "POST", {"title": "Property"})["id"] == 89
        with pytest.raises(HTTPException):
            r.provision(4, None)
        assert server.puts == [4]


@pytest.mark.anyio
async def test_host(monkeypatch):
    import asyncio

    async def fake(*args, **kwargs):
        return [(0, 0, 0, "", (ip, 0)) for ip in addresses]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fake)
    addresses = ["8.8.8.8"]
    await public_host("https://example.invalid/rss")
    addresses.append("::1")
    with pytest.raises(HTTPException):
        await public_host("https://example.invalid/rss")
