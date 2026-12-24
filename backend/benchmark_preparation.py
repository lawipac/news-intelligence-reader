"""Opt-in synthetic benchmark. No Reader login, Miniflux client or dotenv."""

import asyncio
import os
import tempfile
from time import perf_counter
from types import SimpleNamespace

import httpx
from fastapi import FastAPI

from app.audio import Audio, routes
from app.preparation import Selection


async def run():
    a = Audio()
    service = a.preparation
    service.bind(None, lambda key: key == "sample")
    app = FastAPI()
    app.include_router(routes(lambda: a))
    api = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://sample.invalid"
    )
    try:
        health = await a.info("/health")
        print("Local device", health["device"], health["gpu"])
        a.remember(
            SimpleNamespace(
                id=i,
                title=f"Harbour report number {i}.",
                excerpt="The first ferry crossed the bay before sunrise.",
            )
            for i in range(1, 171)
        )

        async def batch(ids, cached=False):
            start = perf_counter()
            b = service.create(Selection(ids=ids), "sample")
            await service.tasks[b]
            elapsed = perf_counter() - start
            row = next(r for r in service.summary()["batches"] if r["id"] == b)
            assert row["cached" if cached else "ready"] == len(ids), row
            duration = sum(a.cache.lookup(f"en:briefing:{i}")["duration"] for i in ids)
            print(
                len(ids),
                "cached" if cached else "new",
                round(elapsed, 3),
                "s",
                round(duration, 2),
                "audio seconds",
                round(len(ids) / elapsed, 2),
                "items/s",
                round(elapsed / duration, 4),
                "RTF",
            )

        async def play(i):
            start = perf_counter()
            job = a.submit(a.items[i], False)
            await a.pending[job["signature"]]
            assert job["state"] == "ready"
            response = await api.get("/audio/" + job["clip"])
            assert response.content[:4] == b"RIFF"
            return round((perf_counter() - start) * 1000, 1)

        offset = 1
        for size in (10, 50, 100):
            ids = list(range(offset, offset + size))
            offset += size
            await batch(ids)
            await batch(ids, True)
        for _ in range(20):
            response = await api.post("/audio/status", json={"ids": ids})
            assert list(response.json().values()) == ["cached"] * 100
        b = service.create(Selection(ids=list(range(161, 169))), "sample")
        await asyncio.sleep(0.06)
        print("Hit through WAV during batch ms", [await play(i) for i in range(1, 11)])
        print("Missing through WAV during batch ms", await play(169))
        service.control(b, "pause", "sample")
        await service.tasks[b]
        assert service.get(b)["state"] == "paused"
        p = a.cache.p.model_copy(update={"speed": 0.95})
        service.settings(p)
        a.cache.save(p)
        await batch(ids, True)
        service.control(b, "resume", "sample")
        await asyncio.sleep(0.05)
        service.control(b, "cancel", "sample")
        await service.tasks[b]
        assert service.get(b)["state"] == "cancelled"
        print("Cache", a.cache.stats(), "timing ms", a.worker.metrics())
    finally:
        await api.aclose()
        await a.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(
            READER_DATA_DIR=folder,
            READER_KOKORO_BASE_URL="http://127.0.0.1:8880",
            READER_TTS_PROVIDER="kokoro",
        )
        asyncio.run(run())
