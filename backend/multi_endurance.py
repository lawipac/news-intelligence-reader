"""Wall-clock, in-process 3G endurance. No network, no .env, no real accounts."""

import asyncio
import json
import socket
import sys
import tempfile
import time
from contextlib import AsyncExitStack
from pathlib import Path
from unittest.mock import patch

import httpx

from app.multi import HOST, create
from app.review_fixtures import PASSWORD


async def main(seconds):
    start = time.monotonic()
    cycles = 0
    streams = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        async with AsyncExitStack() as stack:
            app = create(root)
            await stack.enter_async_context(app.router.lifespan_context(app))

            async def client(name):
                c = await stack.enter_async_context(
                    httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=app),
                        base_url="http://" + HOST + "/api/",
                        headers={"origin": "http://" + HOST, "x-reader": "1"},
                    )
                )
                r = await c.post(
                    "auth/login",
                    json={"username": name, "password": PASSWORD, "remember": True},
                )
                c.headers["x-reader-device"] = r.raise_for_status().json()["device"]
                return c

            clients = await asyncio.gather(
                *(
                    client(u["username"])
                    for u in list(app.state.fixture.people.values())[:10]
                    for _ in range(3)
                )
            )
            assert (
                app.state.fixture.db.execute("SELECT count(*) FROM keys").fetchone()[0]
                == 10
            )

            async def call(c, path, payload=None):
                r = (
                    await c.get(path)
                    if payload is None
                    else await c.post(path, json=payload)
                )
                return r.raise_for_status().json()

            async def check(i, c):
                uid = i // 3 + 1
                s = await call(c, "auth/session")
                assert s["username"] == app.state.fixture.people[uid]["username"]
                assert s["admin"] == (uid == 1)
                assert len(await call(c, "devices")) == 3
                return (await call(c, "entries?view=all&limit=3"))["items"][0]["id"]

            async def media(c, i, other):
                action = f"mandarin/{i}/play" if cycles % 2 else f"entries/{i}/audio"
                job = await call(c, action, {})
                for _ in range(150):
                    if job["state"] in ("ready", "failed"):
                        break
                    await asyncio.sleep(0.05)
                    job = await call(c, "audio/jobs/" + job["id"])
                assert job["state"] == "ready", job["state"]
                path = "audio/" + job["clip"]
                r = await c.get(path)
                assert r.status_code == 200 and r.content.startswith(b"RIFF"), (
                    r.status_code
                )
                assert (await other.get(path)).status_code == 404

            while True:
                ids = await asyncio.gather(
                    *(check(i, c) for i, c in enumerate(clients))
                )
                assert len(set(ids)) == 1
                entry = ids[0]
                if cycles == 0:
                    for n in (15, 18, 21):
                        await call(
                            clients[n],
                            "preparation",
                            {"ids": [entry], "mode": "bilingual"},
                        )
                    for n in range(0, 30, 3):
                        (
                            await clients[n].put(
                                f"entries/{entry}/star", json={"starred": bool(n % 2)}
                            )
                        ).raise_for_status()
                for n in range(0, 30, 3):
                    item = await call(clients[n + 1], f"entries/{entry}")
                    assert item["starred"] == bool(n % 2)
                await asyncio.gather(
                    *(media(clients[n], entry, clients[n + 3]) for n in range(0, 15, 3))
                )
                streams += 5
                cycles += 1
                elapsed = time.monotonic() - start
                if cycles <= 2 or cycles % 10 == 0 or elapsed >= seconds:
                    print(
                        json.dumps(
                            {
                                "seconds": round(elapsed, 2),
                                "cycles": cycles,
                                "streams": streams,
                                "sessions": 30,
                                "users": 10,
                            }
                        ),
                        flush=True,
                    )
                if elapsed >= seconds:
                    break
                await asyncio.sleep(min(30, seconds - elapsed))
            for n in (6, 7, 8):
                a = app.state.spaces[n].audio
                assert a.cache.stats()["count"] >= 2
    print("PASS", flush=True)


if __name__ == "__main__":
    with (
        asyncio.Runner() as runner,
        patch.object(
            socket.socket, "connect", side_effect=AssertionError("No network")
        ),
    ):
        runner.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 14400))
