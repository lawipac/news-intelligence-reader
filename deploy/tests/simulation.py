"""Isolated MockTransport exercise inside a disconnected Linux container."""

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi import HTTPException

sys.path.insert(0, str(Path.cwd()))
from app import deployment, multi, translation
from app.site_accounts import SiteAccounts


async def run(folder):
    keyfile = folder / "translation.key"
    keyfile.write_text("x" * 40)
    os.environ["READER_TRANSLATION_KEY_FILE"] = str(keyfile)
    os.environ["READER_DATA_DIR"] = str(folder)
    keys = []
    calls = 0
    online = False

    def upstream(req):
        assert req.url.host == "miniflux"
        assert "authorization" in req.headers or (
            keys and req.headers["x-auth-token"] == keys[0]["token"]
        )
        if req.url.path == "/v1/me":
            return httpx.Response(
                200, json={"id": 51, "username": "synthetic", "is_admin": True}
            )
        assert req.url.path == "/v1/api-keys"
        if req.method == "POST":
            assert not keys
            keys.append(
                {
                    "user_id": 51,
                    "id": 20,
                    "token": "mock-session-only",
                    "description": "reader-app",
                }
            )
            return httpx.Response(201, json=keys[0])
        return httpx.Response(200, json=keys)

    def provider(req):
        nonlocal calls
        calls += 1
        if not online:
            raise httpx.ConnectError("Offline")
        assert req.url.host == "translate.invalid"
        return httpx.Response(
            200,
            json={
                "title": "合成新闻",
                "excerpt": "测试内容",
                "model": translation.PRIMARY,
                "policy": "test",
                "glossary": "a" * 64,
                "version": "b" * 64,
                "ms": 42,
                "validated": True,
                "target": "zh-Hans",
            },
        )

    for restart in range(2):
        source = httpx.MockTransport(upstream)
        registry = SiteAccounts(folder / "multi", folder / "keys", source)
        registry.instance = os.environ["MINIFLUX_INSTANCE_ID"]
        registry.test_transport = source
        registry.media_transport = httpx.MockTransport(provider)
        public = os.environ["READER_PUBLIC_URL"]
        app = multi.create(
            folder / "multi",
            registry=registry,
            public=public,
            assets=Path("/app/frontend/dist"),
        )
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url=public,
                headers={"origin": public, "x-reader": "1"},
            ) as c,
        ):
            r = await c.post(
                "/api/auth/login",
                json={"username": "synthetic", "password": "example-only"},
            )
            assert r.status_code == 200 and "Secure" in r.headers["set-cookie"]
            c.headers["x-reader-device"] = r.json()["device"]
            assert (await c.get("/api/auth/session")).is_success
            w = app.state.spaces[51]
            t = w.translation
            t.remember([SimpleNamespace(id=55, title="Ferry", excerpt="On time")])
            j = translation.Job(source=t.status(55)["source"])
            if not restart:
                try:
                    await t.submit(55, j, lambda: True)
                except HTTPException as exc:
                    assert exc.status_code == 503
                else:
                    raise RuntimeError("Expected offline translation")
                assert (
                    t.db.execute(
                        "select count(*) from translation_failures"
                    ).fetchone()[0]
                    == 0
                )
                online = True
                await t.submit(55, j, lambda: True)
                online = False
            prior = calls
            assert (await t.submit(55, j, lambda: True))["active"]
            assert calls == prior
            assert len(keys) == 1 and deployment.enabled()
    print(
        "Mock login, encrypted credential reuse, Studio outage, recovery and offline cache passed"
    )


with tempfile.TemporaryDirectory() as tmp:
    asyncio.run(run(Path(tmp)))
