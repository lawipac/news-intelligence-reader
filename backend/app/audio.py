"""Authenticated local narration of server-resolved samples or verified dev entries."""

import asyncio
import os
import re
import sqlite3
import time
import wave
from uuid import uuid4

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import history
from .audio_cache import Cache, Preferences, briefing


class Batch(BaseModel):
    ids: list[int] = Field(max_length=100)


class Audio:
    def __init__(self, transport=None, *, dev=False):
        url = os.getenv("READER_KOKORO_BASE_URL", "http://127.0.0.1:8880")
        if (
            url != "http://127.0.0.1:8880"
            or os.getenv("READER_TTS_PROVIDER", "kokoro") != "kokoro"
        ):
            raise RuntimeError("Only local Kokoro is supported")
        self.timeout = int(os.getenv("READER_KOKORO_TIMEOUT_SECONDS", "90"))
        if not 1 <= self.timeout <= 180:
            raise RuntimeError("Invalid narration timeout")
        self.http = httpx.AsyncClient(
            base_url=url,
            trust_env=False,
            transport=transport,
            timeout=httpx.Timeout(self.timeout, connect=5),
        )
        self.cache = Cache(history.database().parent, dev=dev)
        self.jobs = {}
        self.pending = {}
        self.worker = asyncio.Lock()
        self.items = {}
        self.last_prune = 0

    async def close(self):
        tasks = list(self.pending.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.http.aclose()
        self.cache.db.close()

    def remember(self, items):
        for item in items:
            self.items[item.id] = item

    async def info(self, path):
        async with asyncio.timeout(5):
            r = await self.http.get(path)
            r.raise_for_status()
            return r.json()

    async def revision(self):
        try:
            rev = (await self.info("/v1/narration/revision"))["revision"]
            if re.fullmatch("[a-f0-9]{64}", rev):
                return rev
        except (httpx.HTTPError, TimeoutError, KeyError, TypeError, ValueError):
            pass
        return None

    async def render(self, q):
        async with self.http.stream("POST", "/v1/audio/speech", json=q) as r:
            r.raise_for_status()
            identity = r.headers["X-Narration-ID"]
            if (
                not re.fullmatch("[a-f0-9]{64}", identity)
                or r.headers.get("content-type") != "audio/wav"
            ):
                raise ValueError
            data = bytearray()
            async for chunk in r.aiter_bytes():
                if len(data) + len(chunk) > 48_000_000:
                    raise ValueError
                data.extend(chunk)
            return identity, bytes(data)

    async def work(self, job, article, key, q, force):
        c = self.cache
        try:
            async with self.worker:
                start = time.perf_counter()
                job["state"] = "generating"
                async with asyncio.timeout(self.timeout):
                    rev = await self.revision()
                    old = c.lookup(key)
                    if c.valid(old):
                        job["previous"] = old["id"]
                        c.pin(old["id"])
                        if not force:
                            same = not rev or rev == old["revision"]
                            if not same and q["enhanced"]:
                                r = await self.http.post(
                                    "/v1/narration/preview", json=q
                                )
                                r.raise_for_status()
                                same = r.json()["identity"] == old["identity"]
                                if same:
                                    with c.db:
                                        c.db.execute(
                                            "UPDATE clips SET revision=? WHERE id=?",
                                            (rev, old["id"]),
                                        )
                            if same:
                                job.update(
                                    state="ready",
                                    clip=old["id"],
                                    hit=True,
                                    offline=not rev,
                                )
                                c.pin(old["id"])
                                return
                    if not rev:
                        raise ConnectionError
                    identity, data = await self.render(q)
                    uid = c.publish(article, key, q, identity, rev, data)
                    if not force:
                        c.pin(uid)
                    job.update(state="ready", clip=uid, hit=False)
        except (
            TimeoutError,
            OSError,
            EOFError,
            wave.Error,
            sqlite3.Error,
            httpx.HTTPError,
            KeyError,
            TypeError,
            ValueError,
        ) as exc:
            job.update(
                state="failed",
                unavailable=isinstance(
                    exc, (ConnectionError, TimeoutError, httpx.TransportError, OSError)
                ),
                error="Cache write failed"
                if isinstance(exc, OSError)
                and not isinstance(exc, (ConnectionError, TimeoutError))
                else "Narration unavailable. Check Kokoro and retry.",
            )
        finally:
            if job["state"] in ("ready", "failed"):
                job["ms"] = round((time.perf_counter() - start) * 1000, 1)
            self.pending.pop(key, None)

    def submit(self, item, force):
        key, q, fallback = briefing(item, self.cache.p)
        if not re.search("[a-zA-Z]", q["input"]):
            raise HTTPException(422, "No English text available for narration")
        if len(q["input"]) > 6500:
            raise HTTPException(422, "Try headline only")
        if key in self.pending:
            active = next(
                j
                for j in self.jobs.values()
                if j["signature"] == key and j["state"] in ("queued", "generating")
            )
            if force and not active["force"]:
                raise HTTPException(409, "Wait for current narration")
            return active
        if len(self.pending) >= 21:
            raise HTTPException(429, "Audio queue full")
        if len(self.jobs) >= 256:
            del self.jobs[
                next(
                    k for k, j in self.jobs.items() if j["state"] in ("ready", "failed")
                )
            ]
        jid = uuid4().hex
        job = {
            "id": jid,
            "state": "queued",
            "signature": key,
            "force": force,
            "fallback": fallback,
        }
        self.jobs[jid] = job
        self.pending[key] = asyncio.create_task(self.work(job, item.id, key, q, force))
        return job


def routes(current):
    router = APIRouter()

    @router.get("/audio/system")
    async def system():
        a = current()
        try:
            h = await a.info("/health")
            return {
                "ready": bool(await a.revision()),
                "device": h["device"],
                "gpu": h["gpu"],
                "precision": h["precision"],
                "voices": h["voices"],
            }
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
            return {"ready": False}

    @router.get("/audio/voices")
    async def voices():
        try:
            v = (await current().info("/v1/voices"))["voices"]
            if (
                isinstance(v, list)
                and v
                and all(re.fullmatch("[ab][fm]_[a-z]+", s) for s in v)
            ):
                return v
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
            pass
        raise HTTPException(503, "Kokoro voices unavailable")

    @router.get("/audio/preferences")
    async def preferences():
        return current().cache.p

    @router.put("/audio/preferences")
    async def save(p: Preferences):
        available = await voices()
        if p.voice not in available or (
            p.mix is not None and (p.mix not in available or p.mix[0] != p.voice[0])
        ):
            raise HTTPException(422, "Choose matching voices")
        current().cache.save(p)
        return p

    @router.post("/audio/status")
    async def status(batch: Batch):
        a = current()
        c = a.cache
        if time.monotonic() - a.last_prune > 60:
            c.prune()
            a.last_prune = time.monotonic()
        rev = await a.revision() if batch.ids and c.stats()["count"] else None
        result = {}
        for i in batch.ids:
            if i not in a.items:
                continue
            key, _, _ = briefing(a.items[i], c.p)
            row = c.lookup(key)
            if key in a.pending:
                state = "generating"
            elif row and c.path(row).exists():
                state = (
                    "offline"
                    if not rev
                    else "cached"
                    if rev == row["revision"]
                    else "outdated"
                )
            elif c.db.execute("SELECT 1 FROM clips WHERE article=?", (i,)).fetchone():
                state = "outdated"
            else:
                state = "missing"
            result[i] = state
        return result

    def submit(entry_id, force):
        a = current()
        if entry_id not in a.items:
            raise HTTPException(404, "Refresh the article list")
        return a.submit(a.items[entry_id], force)

    @router.post("/entries/{entry_id}/audio")
    async def play(entry_id: int):
        job = submit(entry_id, False)
        a = current()
        key = job["signature"]
        task = a.pending.get(key)
        if task and a.cache.lookup(key):
            # Return fast cache hits in the first response. A slow check keeps
            # running under its existing job ID, without holding up controls.
            await asyncio.wait({task}, timeout=0.035)
        return job

    @router.post("/entries/{entry_id}/audio/prepare")
    async def prepare(entry_id: int):
        # Never queue speculative work behind an explicit request.
        if current().pending:
            raise HTTPException(409, "Preparation deferred")
        return submit(entry_id, False)

    @router.post("/entries/{entry_id}/audio/regenerate")
    async def regenerate(entry_id: int):
        return submit(entry_id, True)

    @router.get("/audio/jobs/{jid}")
    async def job(jid: str):
        result = current().jobs.get(jid)
        if not result:
            raise HTTPException(404, "Job expired. Retry.")
        return result

    @router.get("/audio/cache")
    async def stats():
        return current().cache.stats()

    @router.delete("/audio/cache")
    async def clear():
        c = current().cache
        c.prune(clear=True)
        return c.stats()

    @router.post("/audio/{uid}/keep")
    async def keep(uid: str):
        c = current().cache
        if not c.get(uid):
            raise HTTPException(404)
        c.pin(uid)
        return {"ok": True}

    @router.get("/audio/{uid}")
    async def stream(uid: str):
        c = current().cache
        row = c.get(uid)
        if not c.valid(row):
            raise HTTPException(404, "Audio unavailable")
        c.pin(uid)
        return FileResponse(c.path(row), media_type="audio/wav")

    return router
