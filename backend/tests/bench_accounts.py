"""Run explicitly via pytest with --disable-socket -s. No live providers."""

import asyncio
import time
from collections import defaultdict
from statistics import median

import httpx
import pytest
from test_live_accounts import Server

from app.live_accounts import LiveAccounts
from app.multi import create
from app.review_fixtures import mock_voice


@pytest.mark.anyio
async def test_latency(tmp_path, monkeypatch):
    results = defaultdict(list)
    delays = 0.1
    for i in range(7):
        base = tmp_path / str(i)
        monkeypatch.setenv("READER_DATA_DIR", str(base))
        server = Server()
        calls = []

        def sync(r, calls=calls, server=server):
            calls.append(r.url.path)
            time.sleep(delays)
            return server(r)

        async def upstream(r, calls=calls, server=server):
            calls.append(r.url.path)
            await asyncio.sleep(delays)
            return server(r)

        root = base / "multi"
        registry = LiveAccounts(root, base / "keys", httpx.MockTransport(sync))
        registry.test_transport = httpx.MockTransport(upstream)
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

            async def get(path):
                return (await c.get(path)).raise_for_status()

            for scenario in ("first", "return", "admin", "repeat", "manual", "session"):
                calls.clear()
                start = time.perf_counter()
                if scenario in ("first", "return"):
                    r = await c.post(
                        "/api/auth/login",
                        json={
                            "username": "dev",
                            "password": "sample",
                            "remember": False,
                        },
                    )
                    c.headers["x-reader-device"] = r.raise_for_status().json()["device"]
                    results[scenario + "_auth"].append(
                        ((time.perf_counter() - start) * 1000, len(calls))
                    )
                    await get("/api/auth/session")
                    await get("/api/connection")
                elif scenario == "session":
                    await get("/api/auth/session")
                else:
                    if scenario != "manual" and not hasattr(
                        registry, "directory_cache"
                    ):
                        await get("/admin")
                        await get("/api/auth/session")
                    r = await get(
                        "/api/admin/users"
                        + ("?refresh=true" if scenario == "manual" else "")
                    )
                    assert len(r.json()["users"]) == 2
                results[scenario].append(
                    ((time.perf_counter() - start) * 1000, len(calls))
                )
            assert not server.puts
    for name, values in results.items():
        print(
            name,
            round(median(v[0] for v in values), 1),
            round(max(v[0] for v in values), 1),
            {v[1] for v in values},
        )
