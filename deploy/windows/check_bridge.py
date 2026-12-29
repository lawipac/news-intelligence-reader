"""Local verification with a synthetic ASGI peer, no outbound network."""

import asyncio
from pathlib import Path

import httpx
from studio_bridge import CLIENT, GET, HOST, POST, bridge


async def check():
    for port, paths in GET.items():
        headers = {}
        if port != 8880:
            name = (
                "mandarin-tts-service" if port == 8882 else "news-translation-service"
            )
            key = (
                (Path(__file__).resolve().parents[3] / name / "data/reader.key")
                .read_text("ascii")
                .strip()
            )
            headers = {"Authorization": "Bearer " + key}
        for peer in (HOST, CLIENT):
            transport = httpx.ASGITransport(app=bridge, client=(peer, 12345))
            async with httpx.AsyncClient(
                transport=transport, base_url=f"http://{HOST}:{port}"
            ) as c:
                for path in sorted(paths):
                    r = await c.get(
                        path, headers={**headers, "X-Forwarded-For": CLIENT}
                    )
                    print(port, peer, path, r.status_code)
                    assert r.status_code == (200 if peer == CLIENT else 403)
                if peer == CLIENT:
                    assert (await c.get("/")).status_code == 404
                    assert (await c.post("/v1/settings", json={})).status_code == 404
                    if port != 8880:
                        assert (await c.get("/v1/health")).status_code == 401
                        assert (
                            await c.get(
                                "/v1/health",
                                headers={"Authorization": "Bearer invalid"},
                            )
                        ).status_code in (401, 403)
                    r = await c.post(POST[port], json={}, headers=headers)
                    print(port, "empty payload", r.status_code)
                    assert r.status_code in (400, 422)


asyncio.run(check())
